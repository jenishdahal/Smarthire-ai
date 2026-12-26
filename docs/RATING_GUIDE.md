# Rating guide

Two people who know hiring rate every resume against every job, **separately**.

| Rating | Meaning |
|---|---|
| 0 | Not a fit: you would not consider this person |
| 1 | Partial fit: some requirements met, important ones missing |
| 2 | Good fit: you would invite this person to interview |

Judge skills, experience and education only. Ignore name, gender, age, photo and address.

## Steps
1. Choose at least 8 clearly different jobs and 40 resumes (320 pairs). Use resumes only with consent.
2. Remove names and contact details. Save resumes in `data/labels/resumes/` (number the files).
3. Save each job as a `.txt` file in `data/labels/jobs/`, with the title on the first line.
4. Run `python scripts/make_rating_sheet.py`. Give each rater their own CSV file.
5. When both are filled in, run `python scripts/evaluate_labels.py --backend sbert`.

`data/labels/` is not committed to git. Copy only the summary (`results.md`) into the report.
