"""Evaluate matching on the project's own labelled pairs (graded 0 = no, 1 = partial, 2 = good fit).

For every job, each method ranks all resumes. Reports P@5, nDCG@5 and MRR with bootstrap intervals over jobs,
an ablation, rater agreement, and a hybrid whose weights are fitted on the OTHER jobs only.

Usage:  python scripts/evaluate_labels.py [--backend sbert]
"""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import cohen_kappa_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.matching import engine  # noqa: E402
from app.matching.embeddings import get_embedder  # noqa: E402
from app.matching.tfidf import tfidf_similarities  # noqa: E402
from app.services.cleaning import normalize_text, remove_contact_details  # noqa: E402
from app.services.dictionary import get_education_dictionary, get_skill_dictionary  # noqa: E402
from app.services.job_analyzer import analyze_job  # noqa: E402
from app.services.resume_parser import extract_text, parse_resume  # noqa: E402

PARTS = ["skill", "semantic", "experience", "education"]


def read_ratings(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))[1:]
    out = {}
    for resume, job, value in rows:
        if value.strip() not in {"0", "1", "2"}:
            raise SystemExit(f"{path.name}: rating for {resume} / {job} must be 0, 1 or 2")
        out[resume, job] = int(value)
    return out


def metrics(scores, truth, k=5):
    order = sorted(range(len(scores)), key=lambda i: (-round(float(scores[i]), 8), engine.tie_key(i)))
    ranked = truth[order]
    disc = 1 / np.log2(np.arange(2, k + 2))[: len(truth)]
    ideal = float(((np.sort(truth)[::-1][:k]) * disc).sum())
    precision = float(np.mean(ranked[:k] >= 1))
    ndcg = float((ranked[:k] * disc).sum() / ideal) if ideal else 0.0
    hits = np.flatnonzero(ranked == 2)
    return precision, ndcg, float(1 / (hits[0] + 1)) if len(hits) else 0.0


def interval(values):
    rng = np.random.default_rng(1)
    means = values[rng.integers(0, len(values), (5000, len(values)))].mean(axis=1)
    return np.percentile(means, [2.5, 97.5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="hashing", choices=["hashing", "sbert"])
    ap.add_argument("--dir", default=str(ROOT / "data" / "labels"))
    args = ap.parse_args()
    base = Path(args.dir)
    first, second = read_ratings(base / "ratings_rater1.csv"), read_ratings(base / "ratings_rater2.csv")
    if first.keys() != second.keys():
        raise SystemExit("The two rating files do not cover the same pairs.")
    resumes = sorted({r for r, _ in first})
    jobs = sorted({j for _, j in first})
    if len(jobs) < 3:
        raise SystemExit("Label at least 3 jobs (8 or more is better).")
    kappa = cohen_kappa_score([first[k] for k in sorted(first)], [second[k] for k in sorted(first)], weights="quadratic")

    skills = get_skill_dictionary(str(ROOT / "config" / "skills.json"))
    edu = get_education_dictionary(str(ROOT / "config" / "education.json"))
    embedder = get_embedder({"EMBEDDING_BACKEND": args.backend, "SBERT_MODEL": "sentence-transformers/all-MiniLM-L6-v2"})

    def clean(path):
        raw = path.read_text(encoding="utf-8") if path.suffix == ".txt" else extract_text(str(path), path.suffix)
        return normalize_text(remove_contact_details(raw))

    texts = [clean(base / "resumes" / r) for r in resumes]
    parsed = [parse_resume(t, skills, edu) for t in texts]
    cands = [engine.CandidateSpec(skills.normalize_list(p["skills"]), p["total_experience_years"], p["highest_education"],
                                  [e["field"] for e in p["education"] if e.get("field")], p["certifications"])
             for p in parsed]
    vectors = embedder.encode(texts)

    components, lexical, truth = [], [], []
    for job in jobs:
        description = clean(base / "jobs" / job)
        title = description.split("\n")[0]
        a = analyze_job(description, skills, edu, title)
        spec = engine.JobSpec(title, a["required_skills"], a["preferred_skills"], a["min_experience_years"],
                              a["education_level"], a["education_field"], a["certifications"])
        jv = embedder.encode([description])[0]
        rows = []
        for cand, vec in zip(cands, vectors):
            cos = float(vec @ jv / ((np.linalg.norm(vec) * np.linalg.norm(jv)) or 1))
            res = engine.score_pair(spec, cand, cos, lambda s, pool: skills.related_to(s, pool))
            rows.append([res[f"{p}_score"] for p in PARTS])
        components.append(np.array(rows))
        lexical.append(np.array(tfidf_similarities(description, texts)))
        truth.append(np.array([(first[r, job] + second[r, job]) / 2 for r in resumes]))

    weights = np.array([engine.WEIGHTS[p] for p in PARTS])
    methods = {
        "TF-IDF only": lexical,
        "Embedding only": [c[:, 1] for c in components],
        "Skills only": [c[:, 0] for c in components],
        "Hybrid, hand-set weights": [c @ weights for c in components],
    }
    for i, part in enumerate(PARTS):
        w = weights.copy()
        w[i] = 0
        methods[f"Hybrid without {part}"] = [c @ w for c in components]
    fitted = []
    for j in range(len(jobs)):  # leave one job out
        x = np.vstack([c for i, c in enumerate(components) if i != j]) / 100
        y = np.concatenate([t for i, t in enumerate(truth) if i != j]) >= 1.5
        if y.all() or not y.any():
            raise SystemExit("Fitting needs both good and not-good pairs in the training jobs.")
        model = LogisticRegression(class_weight="balanced").fit(x, y)
        fitted.append(model.decision_function(components[j] / 100))
    methods["Hybrid, fitted weights (logistic regression)"] = fitted

    lines = ["# Evaluation on labelled pairs", "",
             f"- {len(resumes)} resumes x {len(jobs)} jobs = {len(first)} pairs, two raters",
             f"- Rater agreement (quadratic weighted kappa): {kappa:.2f}",
             f"- Embedding backend: {embedder.name}", "",
             "| Method | P@5 | nDCG@5 (95% CI) | MRR |", "|---|---|---|---|"]
    for name, scores in methods.items():
        t = np.array([metrics(s, y) for s, y in zip(scores, truth)])
        lo, hi = interval(t[:, 1])
        lines.append(f"| {name} | {t[:, 0].mean():.2f} | {t[:, 1].mean():.3f} ({lo:.2f} to {hi:.2f}) | {t[:, 2].mean():.2f} |")
    report = "\n".join(lines) + "\n"
    (base / "results.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
