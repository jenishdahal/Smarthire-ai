"""Generate fictional sample resumes as PDF (reportlab) and DOCX (python-docx) in sample_data/resumes/.
Usage: python scripts/generate_sample_resumes.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.services.sample_content import JOBS, RESUMES  # noqa: E402

SECTIONS = {"Summary", "Experience", "Education", "Skills", "Certifications", "Languages"}


def make_docx(key, text, out):
    import docx
    d = docx.Document()
    for i, line in enumerate(text.strip().splitlines()):
        if i == 0:
            d.add_heading(line, 0)
        elif line.strip() in SECTIONS:
            d.add_heading(line.strip(), 2)
        elif line.startswith("- "):
            d.add_paragraph(line[2:], style="List Bullet")
        elif line.strip():
            d.add_paragraph(line)
    d.save(out)


def make_pdf(key, text, out):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from xml.sax.saxutils import escape
    st = getSampleStyleSheet()
    flow = []
    for i, line in enumerate(text.strip().splitlines()):
        if not line.strip():
            flow.append(Spacer(1, 6))
        elif i == 0:
            flow.append(Paragraph(escape(line), st["Title"]))
        elif line.strip() in SECTIONS:
            flow.append(Paragraph(escape(line.strip()), st["Heading2"]))
        else:
            flow.append(Paragraph(("&bull; " + escape(line[2:])) if line.startswith("- ") else escape(line), st["BodyText"]))
    SimpleDocTemplate(str(out), pagesize=A4).build(flow)


def main():
    out = ROOT / "sample_data" / "resumes"
    out.mkdir(parents=True, exist_ok=True)
    for n, (key, text) in enumerate(RESUMES.items()):
        (make_pdf if n % 2 == 0 else make_docx)(key, text, out / f"{key}.{'pdf' if n % 2 == 0 else 'docx'}")
        (out / f"{key}.txt").write_text(text, encoding="utf-8")
    jobs = ROOT / "sample_data" / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    for j in JOBS:
        (jobs / (j["title"].lower().replace("/", "-").replace(" ", "_") + ".txt")).write_text(j["description"], encoding="utf-8")
    print(f"Wrote {len(RESUMES)} sample resumes (+ .txt sources) and {len(JOBS)} job descriptions.")


if __name__ == "__main__":
    main()
