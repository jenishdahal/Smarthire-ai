"""Independent ground-truth reader for the fictional sample resumes (used only by scripts/evaluate.py).
It deliberately reads the known layout of sample_content.RESUMES instead of calling the production parser."""
import re


def expected_fields(text: str) -> dict:
    lines = [l for l in text.strip().splitlines()]
    contact = lines[1].split("|")
    sections, cur = {}, None
    for l in lines[2:]:
        if l.strip() in ("Summary", "Experience", "Education", "Skills", "Certifications", "Languages"):
            cur = l.strip(); sections[cur] = []
        elif cur and l.strip():
            sections[cur].append(l.strip())
    edu_text = " ".join(sections.get("Education", []))
    level = "master" if re.search(r"Master|MCA", edu_text) else "bachelor"
    return {
        "full_name": lines[0].strip(), "email": contact[0].strip(), "phone": contact[1].strip().replace(" ", ""),
        "location": contact[2].strip(), "highest_education": level,
        "skills": [s.strip() for s in sections["Skills"][0].split(",")],
        "experience_entries": sum(1 for l in sections.get("Experience", []) if re.search(r"(19|20)\d{2}\s*-", l)),
    }
