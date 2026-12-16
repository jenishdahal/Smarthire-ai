# SmartHire AI - Step-by-step guide for VS Code (Windows)

You will build confidence in **stages**. Do not skip ahead: finish each stage's "Check" before the next.

| Stage | Goal | Needs MySQL? |
|---|---|---|
| 0 | Install the tools | - |
| 1 | Open the project in VS Code and run it with demo data | No (uses SQLite automatically) |
| 2 | Understand the code (guided tour) | No |
| 3 | Run the automated tests and the evaluation | No |
| 4 | Switch to MySQL (what your proposal specifies) | Yes |
| 5 | Real Sentence-BERT model (needs internet) | No |
| 6 | Use it: upload your own resumes, jobs, assistant | - |

---
## Stage 0 - Install the tools (once)
1. **Python 3.13** - https://www.python.org/downloads/ . In the installer tick **"Add python.exe to PATH"**. Check in a terminal: `py -3.13 --version`
2. **VS Code** - https://code.visualstudio.com/
3. In VS Code open *Extensions* (Ctrl+Shift+X) and install **Python** (Microsoft) and **Pylance**. Optional: **SQLite Viewer**.
4. **Git** (optional) - https://git-scm.com/

## Stage 1 - Open and run
1. Unzip `smarthire-ai.zip` to a short folder, e.g. `C:\Projects\smarthire-ai` (avoid OneDrive and paths with spaces).
2. VS Code -> **File -> Open Folder...** -> choose `smarthire-ai` -> "Yes, I trust the authors".
3. Open the terminal: **Terminal -> New Terminal** (PowerShell). Run these and wait for each to finish:
```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```
   *If you see "running scripts is disabled"*: run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, answer **Y**, and retry. You should now see `(.venv)` at the start of the prompt. **Why?** A virtual environment keeps this project's libraries separate from the rest of your PC.
4. Tell VS Code to use it: **Ctrl+Shift+P -> "Python: Select Interpreter" -> pick the one inside `.venv`**.
5. Install the libraries (10-20 minutes the first time; `torch` is large):
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```
6. Create your settings file and a secret key:
```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```
   Open `.env` in VS Code. Paste the long text after `SECRET_KEY=`. **For Stage 1, delete (or put `#` in front of) the `MYSQL_*` lines** so the app uses its built-in SQLite file. Save with Ctrl+S.
7. Create the tables, then load the fictional demo data:
```powershell
$env:FLASK_APP = "run.py"
flask init-db
flask seed-demo
```
8. Start the app:
```powershell
python run.py
```
9. Open http://127.0.0.1:5000 in your browser. Sign in with **recruiter@smarthire.demo / Demo12345** (administrator: `admin@smarthire.demo`, same password). Stop the server with **Ctrl+C**.

**Check:** you see the dashboard with 8 candidates, 6 jobs and charts. Click *Matching -> Python Developer -> Why?* and read the score breakdown.

> A `WARNING ... SECRET_KEY` line means `.env` is not filled in. A `WARNING ... SBERT unavailable` line is expected until Stage 5; the app then uses a clearly labelled fallback.

## Stage 2 - Guided code tour (read in this order)
Use **Ctrl+P** to open a file by name. Read, don't memorise. For each file ask: *what goes in, what comes out?*

| Order | File | What to learn |
|---|---|---|
| 1 | `app/matching/engine.py` | **The core algorithm.** The formula `0.40*Skill + 0.30*Semantic + 0.20*Experience + 0.10*Education` and every scoring policy. Pure functions, no database. |
| 2 | `tests/test_engine.py` | Known inputs -> known outputs (proves the formula). |
| 3 | `config/skills.json`, `app/services/dictionary.py` | Skill list, aliases (`py` -> Python) and related skills. |
| 4 | `app/services/resume_parser.py` | PDF/DOCX -> text -> sections -> name, e-mail, skills, experience years. |
| 5 | `app/services/job_analyzer.py` | Job description -> required vs. preferred skills, experience, education. |
| 6 | `app/matching/embeddings.py`, `tfidf.py` | Sentence-BERT embeddings (semantic) vs TF-IDF (keywords), and the labelled fallback. |
| 7 | `app/matching/service.py` | Connects the engine to the database; caching; saving results. |
| 8 | `app/models/` | The tables (ER diagram is in README). |
| 9 | `app/agent/tools.py` then `orchestrator.py` | The AI assistant: approved tools only, validation, step limits, multi-tool plans. |
| 10 | `app/*/routes.py` and `app/templates/` | Web pages: route -> template. |

**Learn by changing:** open `config/skills.json`, add `{"name": "Kotlin Multiplatform", "category": "Mobile", "aliases": ["kmp"]}`, restart, and upload a resume that contains "KMP".

**Debugging in VS Code:** click left of a line number in `engine.py` to set a red breakpoint -> *Run and Debug* (Ctrl+Shift+D) -> create a `launch.json` -> *Flask*, entry `run.py` -> F5. Open a Matching page and the debugger stops there.

## Stage 3 - Tests and evaluation
```powershell
pytest                           # about 125 tests; takes about a minute
python scripts/evaluate.py       # writes docs/evaluation_report.md
```
**Check:** the output ends with `passed`. One skipped test is normal (it needs the real Sentence-BERT model). In VS Code you can also use the **Testing** beaker icon (configure -> pytest -> `tests`).

## Stage 4 - Switch to MySQL
1. Install **MySQL Server 8** (https://dev.mysql.com/downloads/installer/) and remember the root password.
2. Open *MySQL Command Line Client*, log in as root and run:
```sql
CREATE DATABASE smarthire CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'smarthire'@'localhost' IDENTIFIED BY 'choose-a-strong-password';
GRANT ALL PRIVILEGES ON smarthire.* TO 'smarthire'@'localhost';
FLUSH PRIVILEGES;
```
3. In `.env` restore the `MYSQL_*` lines with that password (`MYSQL_USER=smarthire`, `MYSQL_DATABASE=smarthire`).
4. Create the tables with migrations, then (optionally) demo data:
```powershell
flask db upgrade
flask seed-demo
python run.py
```
5. Create your **real administrator** instead of using demo logins: `flask create-admin --email you@example.com --name "Your Name"`

**Check:** in MySQL, `USE smarthire; SHOW TABLES;` lists 16 tables. MySQL could not be tested in the build environment; if something fails, copy the error message and bring it back.

## Stage 5 - Real semantic model (Sentence-BERT)
With internet on:
```powershell
flask download-models
```
Then Settings (admin) shows the embedding backend **all-MiniLM-L6-v2** instead of *hashing-fallback*. Re-run matching and compare scores. Also run `python scripts/evaluate.py --backend sbert` and keep that report for your thesis.

## Stage 6 - Use it with your own data
1. **Upload resumes** (PDF/DOCX), or try the files in `sample_data/resumes/`.
2. Open a candidate -> **Review & edit** -> fix any wrong field -> Save (marks it *verified*).
3. **Jobs -> New job** -> paste a description -> **Analyze description** -> edit the requirements -> Save, set status *Active*.
4. **Matching -> your job -> Run matching**; tick checkboxes to **Compare**; open **Why?** for the explanation.
5. **AI assistant**: choose a job in the selector and ask *"Find the top 5 candidates for this job"* or *"Show candidates missing the required skills"*.
6. Use only fictional or consented data, and delete test candidates when finished.

## When something breaks
Read the **last 10 lines** of the terminal error. Typical fixes:
- No `(.venv)` in the prompt -> run `.\.venv\Scripts\Activate.ps1`.
- `ModuleNotFoundError` -> `pip install -r requirements.txt`.
- Port busy -> set `PORT=5001` in `.env`.
- Stale demo data -> `flask seed-demo --reset`.
