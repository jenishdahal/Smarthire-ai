# Data

## Public evaluation data

| Item | Value |
|---|---|
| Name | Vacancy-resume matching dataset |
| Authors | Natalia Vanetik and Genady Kogan |
| Link | https://github.com/NataliaVanetik/vacancy-resume-matching-dataset |
| Licence | GPL-3.0 |
| Commit used | `7ee8f043c6e31ee94cb67f5e60b069901b533adf` |
| Downloaded | 2026-12-26 |
| Size | 65 anonymised resumes (DOCX), 5 vacancies, 30 resumes ranked by two annotators |

Citation: Vanetik, N., & Kogan, G. (2023). Job vacancy ranking with sentence embeddings, keywords, and
named entities. *Information, 14*(8), 468. https://doi.org/10.3390/info14080468

The files are **not** copied into this repository. `python scripts/prepare_data.py` downloads them.

## Cleaning and normalisation

1. Extract text from DOCX.
2. Unicode NFKC, remove control characters, collapse spaces, wrap very long lines, cap the length.
3. Remove e-mail addresses, links, phone numbers and anonymisation masks.
4. Detect exact and near duplicates (character n-gram cosine of at least 0.95). Labelled resumes are never dropped.
5. Parse each resume, map skill names to `config/skills.json`, and write dates as `YYYY-MM`.
6. Write `data/processed/resumes.jsonl`, `vacancies.jsonl` and `summary.json` (counts at each step and skill coverage).

Names and places are not reliably removed by step 3, so treat the files as personal data and do not publish them.

## Limits

Software developer roles only, a small sample, weak agreement between annotators, and many resumes where
the parser finds no experience years or education level (see `data/processed/summary.json`).

## Demo data

`sample_data/` holds fictional resumes written for this project. It is used for demos and tests only.
