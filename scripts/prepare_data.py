"""Download, clean and normalise the public evaluation dataset.

Dataset: Vanetik & Kogan vacancy-resume matching dataset (GPL-3.0), pinned to one commit.
Raw files go to data/raw/ and cleaned files to data/processed/. Neither is committed: see data/README.md.

Steps: download -> extract text -> normalise (Unicode, spaces, line length) -> remove contact details
-> drop exact and near duplicates -> parse, normalise skill names and dates -> write JSON Lines + a summary.

Usage:  python scripts/prepare_data.py
"""
import ast
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402

from app.services.cleaning import normalize_text, remove_contact_details  # noqa: E402
from app.services.dictionary import get_education_dictionary, get_skill_dictionary, clean_token  # noqa: E402
from app.services.job_analyzer import analyze_job  # noqa: E402
from app.services.resume_parser import _month_index, extract_text, parse_resume  # noqa: E402

URL = "https://github.com/NataliaVanetik/vacancy-resume-matching-dataset"
COMMIT = "7ee8f043c6e31ee94cb67f5e60b069901b533adf"
RAW = ROOT / "data" / "raw" / "vanetik"
OUT = ROOT / "data" / "processed"
ANNOTATIONS = "annotations-for-the-first-30-vacancies.txt"


def download():
    if not (RAW / ".git").exists():
        subprocess.run(["git", "clone", "--quiet", URL, str(RAW)], check=True)
    subprocess.run(["git", "-C", str(RAW), "checkout", "--quiet", COMMIT], check=True)


def read_rankings():
    """Two arrays (one per annotator) of 30 x 5 values, parsed as data (never executed)."""
    text = re.sub(r"#[^\n]*", "", (RAW / ANNOTATIONS).read_text(encoding="utf-8"))
    blocks = re.split(r"ANNOTATOR_\d_RANKINGS\s*=", text)[1:]
    return [ast.literal_eval(b.strip()) for b in blocks]


def near_duplicates(rows, threshold=0.95):
    """Pairs of resumes whose character n-gram TF-IDF cosine is at least the threshold."""
    matrix = TfidfVectorizer(analyzer="char_wb", ngram_range=(5, 5)).fit_transform([r["text"].lower() for r in rows])
    sims = (matrix @ matrix.T).toarray()
    return [(rows[i]["id"], rows[j]["id"]) for i in range(len(rows)) for j in range(i + 1, len(rows))
            if sims[i, j] >= threshold]


def iso_date(value):
    """'Jan 2021' / '01/2021' / '2021' -> 'YYYY-MM' (or 'YYYY'); 'present' is kept."""
    parts = _month_index(value or "")
    if not parts:
        return None
    if (value or "").strip().lower() in ("present", "current", "now", "ongoing", "till date", "today"):
        return "present"
    return f"{parts[0]:04d}" if re.fullmatch(r"\d{4}", value.strip()) else f"{parts[0]:04d}-{parts[1]:02d}"


def skill_coverage(rows, skills):
    """Share of items listed in skills sections that the skill dictionary recognises."""
    tokens = [t.strip(" .-").split(":")[-1].strip() for r in rows
              for t in re.split(r"[,;|•\n]+", r["sections"].get("skills") or "")]
    tokens = [t for t in tokens if t and len(t.split()) <= 3]
    known = sum(clean_token(t) in skills.canonical for t in tokens)
    return round(known / len(tokens), 2) if tokens else None


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def main():
    download()
    OUT.mkdir(parents=True, exist_ok=True)
    skills = get_skill_dictionary(str(ROOT / "config" / "skills.json"))
    edu = get_education_dictionary(str(ROOT / "config" / "education.json"))
    first, second = read_rankings()

    resumes, seen, duplicates, failed = [], {}, [], []
    for path in sorted((RAW / "CV").glob("*.docx"), key=lambda p: int(p.stem)):
        number = int(path.stem)
        try:
            text = normalize_text(remove_contact_details(extract_text(str(path), "docx")))
        except Exception as exc:
            failed.append({"id": number, "error": str(exc)})
            continue
        digest = hashlib.sha256(re.sub(r"\W+", "", text.lower()).encode()).hexdigest()
        if digest in seen:
            duplicates.append({"id": number, "same_as": seen[digest]})
            if number > len(first):  # labelled resumes are kept so that no human judgement is lost
                continue
        seen.setdefault(digest, number)
        parsed = parse_resume(text, skills, edu)
        row = {"id": number, "text": text, "skills": skills.normalize_list(parsed["skills"]),
               "experience_years": parsed["total_experience_years"], "education_level": parsed["highest_education"],
               "education": parsed["education"], "experience": parsed["experience"],
               "certifications": parsed["certifications"], "summary": parsed["summary"], "sections": parsed["sections"]}
        if number <= len(first):
            row["ranks_annotator_1"] = first[number - 1]
            row["ranks_annotator_2"] = second[number - 1]
        resumes.append(row)

    vacancies = []
    with open(RAW / "5_vacancies.csv", encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            text = normalize_text(remove_contact_details(r["job_description"]))
            vacancies.append({"id": r["id"], "title": r["job_title"].strip(), "description": text,
                              **{k: v for k, v in analyze_job(text, skills, edu, r["job_title"]).items()
                                 if k not in ("evidence", "notes")}})

    near = near_duplicates(resumes)
    drop = {b for a, b in near if b > len(first)}  # never drop a labelled resume
    resumes = [r for r in resumes if r["id"] not in drop]
    for r in resumes:
        for e in r["experience"]:
            e["start_iso"], e["end_iso"] = iso_date(e.get("start")), iso_date(e.get("end"))

    write_jsonl(OUT / "resumes.jsonl", resumes)
    write_jsonl(OUT / "vacancies.jsonl", vacancies)
    summary = {
        "source": URL, "commit": COMMIT, "resumes_kept": len(resumes),
        "resumes_labelled": sum("ranks_annotator_1" in r for r in resumes), "vacancies": len(vacancies),
        "files_found": len(list((RAW / "CV").glob("*.docx"))), "exact_duplicates": duplicates, "failed": failed,
        "near_duplicate_pairs": near, "near_duplicates_removed": sorted(drop),
        "skill_dictionary_coverage": skill_coverage(resumes, skills),
        "without_experience_years": sum(r["experience_years"] is None for r in resumes),
        "without_education_level": sum(r["education_level"] is None for r in resumes),
        "without_skills": sum(not r["skills"] for r in resumes),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
