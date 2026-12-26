# SmartHire AI
**AI-Based Resume Recommendation and Intelligent Job Matching System Using NLP**

MCA final-year project · Genish Dahal · Gomendra Multiple College · Purbanchal University

SmartHire AI parses PDF/DOCX resumes into structured profiles, analyses job descriptions, scores every candidate-job pair with a transparent **hybrid algorithm**, ranks candidates, explains every score, recommends jobs for candidates, and offers an **AI recruitment assistant** that works only through approved, validated application tools. It is a **decision-support tool**: it never accepts or rejects candidates - a human recruiter makes every decision.

> **Honesty notes** - read before presenting results
> * No language model is trained here. Pretrained components are used: spaCy (`en_core_web_sm`), Sentence-BERT (`all-MiniLM-L6-v2`), scikit-learn TF-IDF.
> * Scores are estimates from job-related qualifications (skills, semantics, experience, education). Names, photos, gender, age, contact data and location are **never** used.
> * The numbers in `docs/evaluation_report.md` come from a **fictional, clean, synthetic** dataset with author-defined labels. They are a sanity check, **not** real-world accuracy.
> * On human-ranked public data, the hybrid score with the proposal weights has **not** beaten TF-IDF. See `docs/EVALUATION_offline.md` and `data/README.md`.
> * `docs/evaluation_report.md` was generated with the hashing fallback, **not** Sentence-BERT.
> * Scanned (image-only) PDFs are flagged **OCR required**; this project does not perform OCR.

## 1. Features
| Area | What is implemented |
|---|---|
| Auth & roles | Registration (recruiter), login/logout, hashed passwords, Administrator & Recruiter roles, CSRF, rate-limited login, ownership scoping (recruiters only see their own data) |
| Resumes | Multi-file PDF/DOCX upload with progress, extension + MIME + magic-byte validation, size limit, random stored names, private storage, duplicate detection (file hash and e-mail), OCR-needed / corrupted handling |
| Parsing | Regex + section parsing + spaCy fallback + configurable skill dictionary (`config/skills.json`): name, e-mail, phone, location, skills, education (degree/field/institution), experience (titles, employers, dates, merged non-overlapping years), certifications, languages; per-field confidence badges; manual review/edit |
| Jobs | Full CRUD, Draft/Active/Paused/Closed, NLP requirement analysis (editable before saving), no invented mandatory requirements |
| Matching | `Final = 0.40·Skill + 0.30·Semantic + 0.20·Experience + 0.10·Education` (all 0-100) in `app/matching/engine.py`; matched/missing/related skills; TF-IDF shown as supporting evidence only; explanation pages, comparison, CSV export |
| Reverse recs | Candidate → active (not closed/paused/draft/expired) jobs with the same engine |
| Assistant | Intent + parameter extraction → tool selection → validation/authorization → execution → verification → answer; 11 approved tools; step, time and row limits; local rule-based mode (clearly labelled) and optional LLM planner (Anthropic/OpenAI-compatible) |
| Dashboard | Counts, average score, distribution/job/pipeline charts - all computed from the database; onboarding state when empty |
| Admin | Users, activity log (audit trail), settings & system information |
| Security | CSRF, CSP (no inline scripts), output escaping, ORM only (no raw SQL), authorised file download, traversal-proof file access, safe error pages |

### Matching policy (documented, deterministic)
* **Skill** - aliases normalised (`py`→Python). `required_coverage = (matched + 0.5·related)/n_required`; with preferred skills: `100·(0.8·required + 0.2·preferred)`. A *related* skill (same configured family, e.g. Flask~Django) earns half credit. A job listing no skills scores a neutral 50 (flagged).
* **Semantic** - cosine similarity of Sentence-BERT embeddings of the job text vs. the candidate's job-relevant text, `100·clip((cos−0.10)/0.90, 0, 1)`; negative/NaN handled safely; embeddings cached in the database.
* **Experience** - no minimum → 100; candidate ≥ minimum → 100; below → proportional; **unknown → not scored (flagged)**.
* **Education** - none required → 100; meets/exceeds → 100; one level below 60; two below 30; unknown is **not scored** (flagged); a stated field of study not found caps the score at 70.

## 2. Architecture
```
Browser (Bootstrap 5 + Chart.js, no CDN)
   │  HTTPS / session cookie / CSRF
Flask app (blueprints: auth, dashboard, candidates, resumes, jobs, matching, agent, admin)
   ├─ services/      resume_parser · job_analyzer · candidate_service · dashboard · seed
   ├─ matching/      engine (pure) · embeddings (SBERT | labelled fallback) · tfidf · service (DB)
   ├─ agent/         tools (approved registry) · orchestrator (planner+executor) · llm (optional)
   └─ models/        SQLAlchemy (MySQL in production, SQLite for tests/dev fallback)
```

## 3. Entity-relationship diagram
```mermaid
erDiagram
  USERS ||--o{ CANDIDATES : owns
  USERS ||--o{ JOBS : owns
  USERS ||--o{ AGENT_CONVERSATIONS : has
  USERS ||--o{ ACTIVITY_LOGS : performs
  CANDIDATES ||--o{ CANDIDATE_SKILLS : has
  SKILLS ||--o{ CANDIDATE_SKILLS : "is in"
  JOBS ||--o{ JOB_SKILLS : requires
  SKILLS ||--o{ JOB_SKILLS : "is in"
  CANDIDATES ||--o{ EDUCATION_RECORDS : has
  CANDIDATES ||--o{ EXPERIENCE_RECORDS : has
  CANDIDATES ||--o{ CERTIFICATIONS : has
  CANDIDATES ||--o{ LANGUAGES : speaks
  CANDIDATES ||--o{ MATCH_RESULTS : scored
  JOBS ||--o{ MATCH_RESULTS : scored
  MATCH_RUNS ||--o{ MATCH_RESULTS : produced
  AGENT_CONVERSATIONS ||--o{ AGENT_MESSAGES : contains
```
Key constraints: unique `users.email`, unique `(candidate_id, job_id)` match pair, `final_score` 0-100 check, enumerated status checks, cascading deletes from candidate/job to dependent rows.

## 4. Setup on Windows (PowerShell) - recommended
### 4.1 Install Python 3.13
Download from https://www.python.org/downloads/ (tick **Add python.exe to PATH**), then check: `py -3.13 --version`.

### 4.2 Install MySQL and create the database
Install MySQL Server 8 (https://dev.mysql.com/downloads/installer/). Then, in *MySQL Command Line Client* as root:
```sql
CREATE DATABASE smarthire CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'smarthire'@'localhost' IDENTIFIED BY 'choose-a-strong-password';
GRANT ALL PRIVILEGES ON smarthire.* TO 'smarthire'@'localhost';
FLUSH PRIVILEGES;
```

### 4.3 Virtual environment, dependencies, configuration
```powershell
cd smarthire-ai
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m spacy download en_core_web_sm
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # paste into SECRET_KEY in .env
notepad .env                                                # set SECRET_KEY; uncomment the MYSQL_* lines and set MYSQL_PASSWORD
```

### 4.4 Create the schema
```powershell
$env:FLASK_APP = "run.py"
flask db upgrade            # applies migrations/ (creates all tables)
```
(Quick alternative without migrations: `flask init-db`.)

### 4.5 Download the NLP models (needs internet once)
```powershell
flask download-models       # Sentence-BERT all-MiniLM-L6-v2 + spaCy en_core_web_sm
```
*Offline use:* run the command on a connected machine, copy `%USERPROFILE%\.cache\huggingface` to the offline machine, and set `HF_HUB_OFFLINE=1`. If the model cannot be loaded and `EMBEDDING_BACKEND=auto`, the app **falls back to a lexical hashing embedder, clearly labelled "not semantic"** in results and in *Settings*. Set `EMBEDDING_BACKEND=sbert` to fail loudly instead.

### 4.6 Create the administrator
```powershell
flask create-admin --email you@example.com --name "Your Name"      # prompts for the password
```
(or set `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `.env` for development and run `flask create-admin`). Admins can then create more users; public registration only creates recruiters (disable with `ALLOW_REGISTRATION=false`).

### 4.7 Load fictional demo data (optional, development only)
```powershell
flask seed-demo             # 8 fictional candidates, 6 jobs, 48 match results
```
Demo logins: `admin@smarthire.demo` and `recruiter@smarthire.demo`, password `Demo12345`. **Never use these in production.** Sample resume files (PDF/DOCX) for upload tests are in `sample_data/resumes/` (regenerate with `python scripts/generate_sample_resumes.py`).

### 4.8 Run
```powershell
python run.py               # or: flask run
```
Open http://127.0.0.1:5000 and sign in.

### 4.9 Tests and evaluation
```powershell
pytest                                   # automated test-suite
python scripts/evaluate.py               # writes docs/evaluation_report.md
python scripts/evaluate.py --backend sbert   # same, with the real Sentence-BERT model (internet needed first time)
python scripts/prepare_data.py               # download and clean the public dataset (needs git and internet)
python scripts/evaluate_public.py --backend sbert   # compare with TF-IDF, writes docs/EVALUATION_sbert.md
```

## 5. Docker
```powershell
Copy-Item .env.example .env     # set SECRET_KEY, MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD
docker compose up --build       # web on http://localhost:5000, MySQL 8 in a volume
docker compose exec web flask create-admin --email you@example.com
docker compose exec web flask download-models
docker compose exec web flask seed-demo   # optional demo data
```
`FLASK_ENV=production` refuses to start without `SECRET_KEY`. Put the app behind HTTPS and set `SESSION_COOKIE_SECURE=true`.

## 6. Optional LLM for the assistant
Leave `LLM_PROVIDER` empty for the **local rule-based agent** (default; works offline; labelled in every reply). To use a model, set in `.env`:
```
LLM_PROVIDER=anthropic          # or: openai  (any OpenAI-compatible endpoint via LLM_BASE_URL)
LLM_API_KEY=...                 # keep in .env only
LLM_MODEL=...                   # optional
```
The LLM can only (1) propose a JSON plan that is validated against the approved tool registry and (2) phrase an answer from tool results. It never receives SQL access, files or secrets. By default candidate names are replaced by `Candidate #id` and e-mail/phone/summary/location are removed before anything is sent (`LLM_SEND_PII=false`). If the provider fails or proposes an unapproved tool, the request is answered by the local agent and labelled as a fallback.

Example requests: *Find the top 10 candidates for the Python Developer job · Find candidates with Python, Flask and at least two years of experience · Explain why this candidate received a 78% match · Show candidates missing the required skills · Recommend suitable jobs for this candidate · Compare the top five candidates for this vacancy · Summarize the candidate pool for the selected job · Show all active jobs · Find candidates whose profiles match this job description: …*

## 7. Security & privacy summary
Password hashing (Werkzeug) · CSRF on all forms/XHR · login/registration/agent rate limits · strict CSP & security headers · ORM-only database access · upload validation + private random filenames + authorised downloads · ownership checks (404 for other users' records) · assistant conversations private to their owner · audit log of important actions · error pages never show stack traces · no secrets in code.

**Data retention & deletion:** a resume and its parsed data exist only while the candidate record exists; deleting a candidate (confirmation required) permanently removes the record, match results and the stored file. Activity-log rows are kept for auditing - purge them according to your organisation's policy (e.g. `DELETE FROM activity_logs WHERE created_at < …`). Do not upload real candidate data to a demo deployment without consent and a lawful basis.

## 8. Troubleshooting
| Problem | Fix |
|---|---|
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `Can't connect to MySQL` / `Access denied` | check `MYSQL_*` in `.env`, that MySQL is running, and the `GRANT` above |
| `cryptography` error with MySQL 8 auth | `pip install cryptography` (already in requirements) |
| `Can't load spaCy model en_core_web_sm` | `python -m spacy download en_core_web_sm` (the app still runs with regex/section parsing) |
| Sentence-BERT cannot download | run `flask download-models` with internet; behind a proxy set `HTTPS_PROXY`; for offline see 4.5. Settings page shows which embedder is active |
| `torch` install is huge/slow | `pip install torch --index-url https://download.pytorch.org/whl/cpu` first |
| PDF says "OCR required" | the PDF is an image; supply a text PDF/DOCX or enter data manually |
| Sessions reset on restart | set a fixed `SECRET_KEY` |

## 9. Project layout
```
app/            config, extensions, models/, auth/, dashboard/, candidates/, resumes/, jobs/, matching/, agent/, admin/,
                services/, utils/, templates/, static/ (css, js, vendor)
config/         skills.json, education.json (editable dictionaries)
migrations/     Alembic migration(s)        tests/   pytest suite
scripts/        generate_sample_resumes.py, evaluate.py        sample_data/   fictional resumes & job descriptions
docs/           evaluation_report.md        Dockerfile · docker-compose.yml · run.py · requirements.txt · .env.example
```

## 10. Known limitations
Parsing is heuristic and tuned on clean English resumes; unusual layouts need review (confidence badges help). No OCR. Skill dictionary covers ~116 skills - extend `config/skills.json`. Matching weights/thresholds are fixed by the project specification and may need tuning. Single-language (English). Not load-tested. MySQL was not available in the build sandbox: the schema and migration were generated and verified on SQLite; MySQL setup follows standard SQLAlchemy/PyMySQL practice but should be confirmed on your machine.

## 11. Labelled evaluation and data protection
See `docs/RATING_GUIDE.md` (how to label resume-job pairs and evaluate them) and `docs/DATA_PROTECTION.md`.
