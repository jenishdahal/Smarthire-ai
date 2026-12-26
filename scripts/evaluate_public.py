"""Compare the hybrid matcher with baselines on human-ranked public data.

For each labelled resume, every method ranks the same 5 vacancies. The reference is the mean of the two
annotators' ranks. Run scripts/prepare_data.py first.

Usage:  python scripts/evaluate_public.py [--backend hashing|sbert]
"""
import argparse
import itertools
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.matching import engine  # noqa: E402
from app.matching.embeddings import get_embedder  # noqa: E402
from app.matching.tfidf import tfidf_similarities  # noqa: E402
from app.services.dictionary import get_skill_dictionary  # noqa: E402
from app.services.profile_text import candidate_semantic_text, job_semantic_text  # noqa: E402

DATA = ROOT / "data" / "processed"
FIXED = (0.4, 0.3, 0.2, 0.1)  # skill, semantic, experience, education (the proposal's weights)


def load(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]


def candidate_text(r):
    return candidate_semantic_text(NS(
        skill_names=r["skills"], summary=r["summary"], sections=r["sections"],
        experience=[NS(title=e.get("title"), employer=e.get("employer"), description=e.get("description"))
                    for e in r["experience"]],
        education=[NS(degree=e.get("degree"), field=e.get("field")) for e in r["education"]],
        certifications=[NS(name=c) for c in r["certifications"]]))


def spearman(pred, truth):
    a, b = rankdata(pred), rankdata(truth)
    return 0.0 if a.std() == 0 or b.std() == 0 else float(np.corrcoef(a, b)[0, 1])


def metrics(scores, human):
    """scores: higher is better. human: mean rank per vacancy, lower is better."""
    best = scores == scores.max()
    top1 = float(np.mean(human[best] == human.min()))  # ties among predicted best are averaged
    gain = 5 - human
    disc = 1 / np.log2(np.arange(2, 5))
    order = np.lexsort((np.arange(5), -scores))[:3]
    ndcg = float((gain[order] * disc).sum() / (np.sort(gain)[::-1][:3] * disc).sum())
    return spearman(scores, -human), top1, ndcg


def weight_grid(step=10):
    for a, b, c in itertools.product(range(step + 1), repeat=3):
        if a + b + c <= step:
            yield np.array([a, b, c, step - a - b - c]) / step


def run(backend):
    resumes, jobs = load("resumes.jsonl"), load("vacancies.jsonl")
    labelled = [r for r in resumes if "ranks_annotator_1" in r]
    skills = get_skill_dictionary(str(ROOT / "config" / "skills.json"))
    embedder = get_embedder({"EMBEDDING_BACKEND": backend, "SBERT_MODEL": "sentence-transformers/all-MiniLM-L6-v2"})
    job_texts = [job_semantic_text(NS(title=j["title"], description=j["description"],
                                      required_skills=j["required_skills"], preferred_skills=j["preferred_skills"]))
                 for j in jobs]
    job_vecs = embedder.encode(job_texts)
    specs = [engine.JobSpec(j["title"], j["required_skills"], j["preferred_skills"], j["min_experience_years"],
                            j["education_level"], j["education_field"], j["certifications"]) for j in jobs]

    tfidf, semantic, parts = [], [], []
    for r in labelled:
        text = candidate_text(r)
        vec = embedder.encode([text])[0]
        tfidf.append(np.array(tfidf_similarities(text, job_texts)))
        cos = [float(vec @ v / ((np.linalg.norm(vec) * np.linalg.norm(v)) or 1)) for v in job_vecs]
        semantic.append(np.array(cos))
        cand = engine.CandidateSpec(r["skills"], r["experience_years"], r["education_level"],
                                    [e["field"] for e in r["education"] if e.get("field")], r["certifications"])
        rows = [engine.score_pair(s, cand, c, lambda sk, pool: skills.related_to(sk, pool)) for s, c in zip(specs, cos)]
        parts.append(np.array([[x["skill_score"], x["semantic_score"], x["experience_score"], x["education_score"]]
                               for x in rows]))

    ann = [np.array([r[f"ranks_annotator_{i}"] for r in labelled], float) for i in (1, 2)]
    human = (ann[0] + ann[1]) / 2

    def table(scores):
        return np.array([metrics(np.round(s, 8), h) for s, h in zip(scores, human)])

    # Tuned hybrid: leave one resume out, pick the weights that do best on the other 29, score the one left out.
    grid = list(weight_grid())
    fit = np.array([[metrics(np.round(p @ w, 8), h)[0] for p, h in zip(parts, human)] for w in grid])
    chosen = [grid[int(np.argmax(np.delete(fit, i, axis=1).mean(axis=1)))] for i in range(len(labelled))]

    results = {
        "TF-IDF (baseline)": table(tfidf),
        f"Embedding only ({embedder.name})": table(semantic),
        "Hybrid, proposal weights": table([p @ np.array(FIXED) for p in parts]),
        "Hybrid, tuned weights": table([p @ w for p, w in zip(parts, chosen)]),
    }
    # Ignores the resume: every resume gets the order the humans preferred on the other resumes.
    results["Same order for everyone"] = table([-np.delete(human, i, axis=0).mean(axis=0) for i in range(len(labelled))])
    rng = np.random.default_rng(0)
    results["Random order"] = np.mean(
        [table([rng.permutation(5).astype(float) for _ in labelled]) for _ in range(1000)], axis=0)
    agreement = (np.mean([spearman(a, b) for a, b in zip(*ann)]),
                 np.mean([np.argmin(a) == np.argmin(b) for a, b in zip(*ann)]))
    return embedder.name, len(labelled), results, agreement, np.mean(chosen, axis=0)


def interval(values, n=5000):
    rng = np.random.default_rng(1)
    means = values[rng.integers(0, len(values), (n, len(values)))].mean(axis=1)
    return np.percentile(means, [2.5, 97.5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="hashing", choices=["hashing", "sbert"])
    args = ap.parse_args()
    name, n, results, agreement, weights = run(args.backend)
    lines = [
        "# Evaluation on human-ranked public data", "",
        "Generated by `scripts/evaluate_public.py`. Data and licence: [data/README.md](../data/README.md).", "",
        f"- Embedding backend: **{name}**",
        f"- {n} resumes, each ranking the same 5 software developer vacancies", "",
        "| Method | Spearman (95% CI) | Top-1 | nDCG@3 |", "|---|---|---|---|",
    ]
    for method, t in results.items():
        lo, hi = interval(t[:, 0])
        lines.append(f"| {method} | {t[:, 0].mean():.3f} ({lo:.2f} to {hi:.2f}) | {t[:, 1].mean():.2f} | {t[:, 2].mean():.3f} |")
    lines += ["", "## Difference from the TF-IDF baseline (Spearman, paired bootstrap)", "",
              "| Method | Difference (95% CI) |", "|---|---|"]
    base = results["TF-IDF (baseline)"][:, 0]
    for method, t in results.items():
        if method.startswith(("Hybrid", "Embedding")):
            d = t[:, 0] - base
            lo, hi = interval(d)
            lines.append(f"| {method} | {d.mean():+.3f} ({lo:+.2f} to {hi:+.2f}) |")
    lines += [
        "", "An interval that includes 0 means this data cannot tell the two methods apart.", "",
        "## Limits", "",
        "- **Same order for everyone** does not read the resume. When it scores higher than a method, the human "
        "ranks mostly reflect a general preference between the 5 vacancies, not the fit of each resume. "
        "This data then cannot show that any method matches candidates well.",
        f"- The two annotators agree weakly with each other (Spearman {agreement[0]:.2f}; same first choice for "
        f"{agreement[1]:.0%} of resumes), so no method can be validated strongly on these labels.",
        "- The data is small, covers only software developer roles and uses 5 vacancies.",
        "- Each rank array is read as 'rank of vacancy i', which allows it to be averaged, including ties.",
        "- Tuned weights are chosen without the resume being scored (leave-one-out). The vacancies are shared "
        "across folds, so this does not show performance on new vacancies.",
        f"- Mean tuned weights: skill {weights[0]:.2f}, semantic {weights[1]:.2f}, "
        f"experience {weights[2]:.2f}, education {weights[3]:.2f}.",
    ]
    if "hashing" in name:
        lines.append("- This run did **not** use Sentence-BERT. Run again with `--backend sbert` before reporting.")
    suffix = "sbert" if args.backend == "sbert" else "offline"
    (ROOT / "docs" / f"EVALUATION_{suffix}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
