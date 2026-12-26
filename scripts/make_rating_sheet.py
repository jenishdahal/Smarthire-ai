"""Make blank rating sheets so people can label resume-job pairs.

Put anonymised resumes (.docx/.pdf/.txt) in data/labels/resumes/ and job descriptions (.txt, first line =
title) in data/labels/jobs/. One sheet per rater is written, each in a different random order.

Usage:  python scripts/make_rating_sheet.py
"""
import csv
import random
from pathlib import Path

LABELS = Path(__file__).resolve().parent.parent / "data" / "labels"


def main():
    resumes = sorted(p.name for p in (LABELS / "resumes").glob("*") if p.suffix.lower() in {".docx", ".pdf", ".txt"})
    jobs = sorted(p.name for p in (LABELS / "jobs").glob("*.txt"))
    if not resumes or not jobs:
        raise SystemExit("Add resumes to data/labels/resumes/ and job .txt files to data/labels/jobs/ first.")
    pairs = [(r, j) for r in resumes for j in jobs]
    for rater in (1, 2):
        out = LABELS / f"ratings_rater{rater}.csv"
        if out.exists():
            raise SystemExit(f"{out} already exists; not overwriting ratings.")
        random.Random(rater).shuffle(pairs)
        with open(out, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["resume", "job", "rating_0_no_1_partial_2_good"])
            writer.writerows([r, j, ""] for r, j in pairs)
        print(f"{out}: {len(pairs)} pairs")


if __name__ == "__main__":
    main()
