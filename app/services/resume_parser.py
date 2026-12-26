"""Resume text extraction (PyMuPDF / python-docx) and structured parsing.

Techniques: regular expressions (contact data, dates), section-based parsing, configurable
skill/education dictionaries, and optional spaCy NER (PERSON/GPE) used only as a low-confidence
fallback. Nothing is invented: fields that cannot be found are None / empty and flagged "missing".
"""
import logging
import re
from datetime import date

from .cleaning import normalize_text
from .dictionary import clean_token

log = logging.getLogger(__name__)
MAX_PDF_PAGES = 30

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_NUMERIC = r"(?:(?:0?[1-9]|1[0-2])[/.](?:19|20)\d{2}|(?:19|20)\d{2}[-/](?:0[1-9]|1[0-2])(?!\d))"
_DATE = rf"(?:{_NUMERIC}|(?:{_MON}\s+)?(?:19|20)\d{{2}})"
RANGE_RE = re.compile(rf"(?P<s>{_DATE})\s*(?:-|–|—|to|until)\s*(?P<e>{_DATE}|present|current|now|ongoing|till date|today)", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w.])(\+?\d[\d\s().-]{7,18}\d)(?![\w])")
YEARS_STATED_RE = re.compile(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)['’]?(?:\s+of)?\s+(?:professional\s+|relevant\s+|work\s+|industry\s+)?experience", re.I)
BULLET_RE = re.compile(r"^\s*[•\-\*▪●◦·–]\s*")

SECTION_ALIASES = {
    "summary": ["summary", "professional summary", "profile", "career objective", "objective", "about me", "about", "personal statement"],
    "experience": ["experience", "work experience", "professional experience", "employment history", "employment", "work history", "career history", "internship", "internships"],
    "education": ["education", "academic background", "academic qualifications", "qualifications", "education and training", "academics"],
    "skills": ["skills", "technical skills", "core skills", "key skills", "core competencies", "skills and tools", "technologies", "tools and technologies", "technical proficiency", "expertise"],
    "certifications": ["certifications", "certificates", "licenses", "licenses and certifications", "courses", "training", "certification"],
    "languages": ["languages", "language skills"],
    "projects": ["projects", "academic projects", "personal projects", "key projects"],
    "other": ["references", "interests", "hobbies", "achievements", "awards", "publications", "volunteer", "declaration", "activities", "extracurricular activities"],
}
_HEADER_LOOKUP = {a: k for k, v in SECTION_ALIASES.items() for a in v}
KNOWN_LANGUAGES = ["English", "Nepali", "Hindi", "Maithili", "Bhojpuri", "Urdu", "Bengali", "Spanish", "French", "German",
                   "Chinese", "Mandarin", "Japanese", "Korean", "Arabic", "Portuguese", "Russian", "Italian", "Tamil",
                   "Telugu", "Marathi", "Gujarati", "Punjabi", "Tibetan", "Newari", "Tharu", "Dutch", "Turkish"]

_nlp = None
_nlp_tried = False


def get_nlp(model_name="en_core_web_sm"):
    global _nlp, _nlp_tried
    if _nlp_tried:
        return _nlp
    _nlp_tried = True
    try:
        import spacy
        _nlp = spacy.load(model_name, disable=["lemmatizer"])
    except Exception as exc:
        log.warning("spaCy model '%s' unavailable (%s); regex/section parsing only.", model_name, exc)
        _nlp = None
    return _nlp


# ----------------------------------------------------------------------------- text extraction
class ExtractionError(Exception):
    def __init__(self, message, status="failed"):
        super().__init__(message)
        self.status = status


def extract_text(path: str, ext: str) -> str:
    ext = ext.lower().lstrip(".")
    if ext == "pdf":
        return normalize_text(_extract_pdf(path))
    if ext == "docx":
        return normalize_text(_extract_docx(path))
    raise ExtractionError("Unsupported file type")


def _extract_pdf(path):
    try:
        import pymupdf
    except ImportError:  # older PyMuPDF
        import fitz as pymupdf
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise ExtractionError(f"Could not open PDF (corrupted or encrypted): {exc}")
    try:
        if doc.needs_pass:
            raise ExtractionError("PDF is password protected")
        if doc.page_count > MAX_PDF_PAGES:
            raise ExtractionError(f"PDF has more than {MAX_PDF_PAGES} pages; this does not look like a resume.")
        pages = [p.get_text("text") for p in doc]
    finally:
        doc.close()
    text = "\n".join(pages).strip()
    if len(re.sub(r"\s+", "", text)) < 40:
        raise ExtractionError("No extractable text found. This looks like a scanned/image-only PDF - OCR is required "
                              "(not performed by this system).", status="needs_ocr")
    return text


def _extract_docx(path):
    try:
        import docx
        d = docx.Document(path)
    except Exception as exc:
        raise ExtractionError(f"Could not open DOCX (corrupted or invalid): {exc}")
    lines = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            cells = []
            for c in row.cells:
                if c.text.strip() and c.text.strip() not in cells:
                    cells.append(c.text.strip())
            if cells:
                lines.append(" | ".join(cells))
    text = "\n".join(lines).strip()
    if len(re.sub(r"\s+", "", text)) < 20:
        raise ExtractionError("Document is empty or contains no readable text.", status="failed")
    return text


# ----------------------------------------------------------------------------- parsing helpers
def _lines(text):
    text = text.replace("\r", "\n").replace(" ", " ").replace("\t", " ")
    return [re.sub(r"[ ]{2,}", " ", l).rstrip() for l in text.split("\n")]


def split_sections(lines):
    """Return ({section: [lines]}, header_lines). Lines before the first header go to 'header'."""
    sections = {"header": []}
    current = "header"
    for line in lines:
        s = line.strip().strip(":").strip()
        key = _HEADER_LOOKUP.get(clean_token(s).replace("&", "and")) if 0 < len(s) <= 45 else None
        if key and not EMAIL_RE.search(s) and not RANGE_RE.search(s):
            current = key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _month_index(d: str):
    """'Jan 2020' / '2020' / 'Present' -> (year, month) tuple or None."""
    d = d.strip().lower()
    if d in ("present", "current", "now", "ongoing", "till date", "today"):
        t = date.today()
        return t.year, t.month
    numeric = re.fullmatch(r"(\d{1,2})[/.](\d{4})", d) or re.fullmatch(r"(\d{4})[-/](\d{2})", d)
    if numeric:
        a, b = (int(x) for x in numeric.groups())
        return (b, a) if b > 12 else (a, b)
    y = re.search(r"(19|20)\d{2}", d)
    if not y:
        return None
    m = re.match(r"([a-z]+)", d)
    month = MONTHS.get(m.group(1)[:3], 1) if m and m.group(1)[:3] in MONTHS else 1
    return int(y.group(0)), month


def _months_between(a, b):
    if not a or not b:
        return None
    return max(0, (b[0] - a[0]) * 12 + (b[1] - a[1]))


def _merge_months(intervals):
    """Union of (start_idx, end_idx) month intervals to avoid double counting overlaps."""
    iv = sorted(intervals)
    total, cur_s, cur_e = 0, None, None
    for s, e in iv:
        if cur_s is None:
            cur_s, cur_e = s, e
        elif s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s, e
    if cur_s is not None:
        total += cur_e - cur_s
    return total


def _strip_range(line):
    return re.sub(r"[\(\[]?\s*" + RANGE_RE.pattern + r"\s*[\)\]]?", " ", line, flags=re.I)


def _split_title_employer(header: str):
    header = BULLET_RE.sub("", header).strip(" |,-–—:;()")
    if not header:
        return None, None
    for sep in (r"\s+at\s+", r"\s*@\s*"):
        parts = re.split(sep, header, maxsplit=1, flags=re.I)
        if len(parts) == 2 and all(p.strip() for p in parts):
            return parts[0].strip(" ,|-"), parts[1].strip(" ,|-")
    for sep in (r"\s*\|\s*", r"\s+[-–—]\s+", r"\s*,\s*"):
        parts = [p.strip() for p in re.split(sep, header) if p.strip()]
        if len(parts) >= 2:
            return parts[0], parts[1]
    return header, None


def parse_experience(lines):
    anchors = [i for i, l in enumerate(lines) if RANGE_RE.search(l)]
    entries = []
    header_idx = []
    for i in anchors:
        text_wo = _strip_range(lines[i]).strip(" |,-–—:;()")
        if len(re.sub(r"[^A-Za-z]", "", text_wo)) >= 3 and not BULLET_RE.match(lines[i]):
            header_idx.append(i)
        else:
            j = i - 1
            while j >= 0 and not lines[j].strip():
                j -= 1
            header_idx.append(j if j >= 0 and (not header_idx or j > header_idx[-1]) else i)
    for n, i in enumerate(anchors):
        m = RANGE_RE.search(lines[i])
        s_idx, e_idx = _month_index(m.group("s")), _month_index(m.group("e"))
        head_i = header_idx[n]
        header_text = _strip_range(lines[head_i]) if head_i == i else lines[head_i]
        title, employer = _split_title_employer(header_text)
        if head_i != i and employer is None:
            # title on header line; employer may be on the date line (e.g. "Acme Corp | Jan 2020 - Present")
            wo = _strip_range(lines[i]).strip(" |,-–—:;()")
            if len(re.sub(r"[^A-Za-z]", "", wo)) >= 3:
                employer = wo
        end = (header_idx[n + 1] if n + 1 < len(anchors) else len(lines))
        desc_lines = [BULLET_RE.sub("", l).strip() for k, l in enumerate(lines[max(head_i, i) + 1:end]) if l.strip()]
        entries.append({
            "title": (title or "")[:200] or None, "employer": (employer or "")[:200] or None,
            "start": m.group("s").strip(), "end": m.group("e").strip().title() if m.group("e").isalpha() else m.group("e").strip(),
            "months": _months_between(s_idx, e_idx), "span": (s_idx, e_idx),
            "description": " ".join(desc_lines)[:1500] or None,
        })
    intervals = [(s[0] * 12 + s[1], e[0] * 12 + e[1]) for en in entries for s, e in [en["span"]] if s and e and e >= s]
    months = _merge_months(intervals) if intervals else None
    return entries, (round(months / 12.0, 1) if months is not None else None)


def parse_education(lines, edu):
    records, cur = [], None
    for raw in lines:
        line = BULLET_RE.sub("", raw).strip()
        if not line:
            continue
        level = edu.detect_level(line)
        inst = None
        for seg in re.split(r"\s*[|,;]\s*|\s+[-–—]\s+", line):
            if any(re.search(rf"\b{w}\b", seg, re.I) for w in edu.institution_words) and len(seg) < 120:
                inst = seg.strip()
                break
        years = re.findall(r"(?:19|20)\d{2}", line)
        if level:
            field = None
            m = re.search(r"(?:\bin\b|\bof\b|\(|,|-)\s*([A-Z][A-Za-z&/ ]{3,60})", line)
            fld = edu.detect_field(line)
            field = fld or (m.group(1).strip() if m else None)
            cur = {"degree": line[:200], "level": level, "field": field, "institution": inst, "year": years[-1] if years else None}
            records.append(cur)
        elif inst:
            if cur and not cur["institution"]:
                cur["institution"] = inst
                if years and not cur["year"]:
                    cur["year"] = years[-1]
            else:
                cur = {"degree": None, "level": None, "field": edu.detect_field(line), "institution": inst,
                       "year": years[-1] if years else None}
                records.append(cur)
        elif cur and years and not cur["year"]:
            cur["year"] = years[-1]
        elif cur and not cur["field"]:
            cur["field"] = edu.detect_field(line)
    return records


def _bullets(lines):
    out = []
    for l in lines:
        l = BULLET_RE.sub("", l).strip()
        if l and len(l) <= 160:
            out.append(l)
    return out


def parse_languages(lines):
    text = " ".join(lines)
    found = []
    for lang in KNOWN_LANGUAGES:
        if re.search(rf"\b{lang}\b", text, re.I) and lang not in found:
            found.append(lang)
    return found


def _is_name_line(line):
    s = line.strip()
    if not s or EMAIL_RE.search(s) or re.search(r"\d", s) or len(s) > 50:
        return False
    if _HEADER_LOOKUP.get(clean_token(s)):
        return False
    toks = s.replace(",", " ").split()
    if not (2 <= len(toks) <= 4):
        return False
    return all(re.fullmatch(r"[A-Za-z][A-Za-z.'’-]*", t) for t in toks)


def parse_header(header_lines, full_text, nlp=None):
    info, conf = {}, {}
    head = [l for l in header_lines if l.strip()][:12]
    for l in head[:6]:
        if _is_name_line(l):
            info["full_name"], conf["full_name"] = l.strip().title() if l.isupper() else l.strip(), "high" if l is head[0] else "medium"
            break
    em = EMAIL_RE.search(full_text)
    if em:
        info["email"], conf["email"] = em.group(0).lower(), "high"
    for m in PHONE_RE.finditer("\n".join(head) if head else full_text[:600]):
        digits = re.sub(r"\D", "", m.group(1))
        if 9 <= len(digits) <= 15 and not RANGE_RE.search(m.group(1)):
            info["phone"], conf["phone"] = m.group(1).strip(), "high"
            break
    # location
    loc = None
    for l in head:
        m = re.search(r"(?:location|address|city|based in)\s*[:\-]\s*(.+)", l, re.I)
        if m:
            loc = re.split(r"\s*[|•]\s*", m.group(1))[0].strip()
            conf["location"] = "high"
            break
    if not loc:
        for l in head:
            for part in re.split(r"\s*[|•·]\s*", l):
                part = part.strip()
                multi = len(re.split(r"\s*[|•·]\s*", l)) > 1
                if re.fullmatch(r"[A-Z][A-Za-z .'-]+,\s*[A-Z][A-Za-z .'-]+(?:,\s*[A-Z][A-Za-z .'-]+)?", part) and \
                        (multi or not _is_name_line(part.replace(",", ""))):
                    if info.get("full_name") and part.startswith(info["full_name"]):
                        continue
                    loc, conf["location"] = part, "medium"
                    break
            if loc:
                break
    if not loc and nlp is not None:
        try:
            doc = nlp("\n".join(head[:8]))
            gpes = [e.text for e in doc.ents if e.label_ in ("GPE", "LOC")]
            if gpes:
                loc, conf["location"] = ", ".join(dict.fromkeys(gpes[:2])), "low"
        except Exception:
            pass
    if not info.get("full_name") and nlp is not None:
        try:
            doc = nlp(full_text[:400])
            persons = [e.text for e in doc.ents if e.label_ == "PERSON" and 2 <= len(e.text.split()) <= 4]
            if persons:
                info["full_name"], conf["full_name"] = persons[0].strip(), "low"
        except Exception:
            pass
    if loc:
        info["location"] = loc[:160]
    for k in ("full_name", "email", "phone", "location"):
        conf.setdefault(k, "missing")
    return info, conf


# ----------------------------------------------------------------------------- main entry
def parse_resume(text: str, skill_dict, edu_dict, nlp=None) -> dict:
    lines = _lines(text)
    sections = split_sections(lines)
    info, conf = parse_header(sections.get("header", []) or lines[:10], text, nlp)

    # skills
    skills_sec = "\n".join(sections.get("skills", []))
    found = skill_dict.extract(text, strict_text=skills_sec)
    extra = []
    for l in sections.get("skills", []):
        l = re.sub(r"^[^:]{1,30}:\s*", "", BULLET_RE.sub("", l))  # drop "Languages:" style labels
        for tok in re.split(r"[,;|•·/]+", l):
            tok = tok.strip(" .-")
            n = skill_dict.normalize(tok) if tok else None
            if (n and n not in found and n not in extra and 2 <= len(tok) <= 30 and len(tok.split()) <= 3
                    and re.search(r"[A-Za-z]", tok) and not tok.lower().startswith(("and ", "etc"))):
                extra.append(n)
    skills = found + extra
    conf["skills"] = "high" if len(found) >= 3 else "medium" if skills else "missing"

    # experience
    exp_lines = sections.get("experience", [])
    entries, years = parse_experience(exp_lines)
    conf["experience"] = "high" if entries and years is not None else "missing"
    years_source = "dates" if years is not None else None
    if years is None:
        m = YEARS_STATED_RE.search(text)
        if m:
            years, years_source = float(m.group(1)), "stated"
            conf["experience_years"] = "low"
    if years is not None and years_source == "dates":
        conf["experience_years"] = "high" if entries else "medium"
    conf.setdefault("experience_years", "missing")

    # education
    edu_lines = sections.get("education", [])
    education = parse_education(edu_lines, edu_dict) if edu_lines else []
    if not education:  # fallback: scan whole document for degree lines
        scan = [l for l in lines if edu_dict.detect_level(l) and any(
            re.search(rf"\b{w}\b", l, re.I) for w in edu_dict.institution_words + ["degree", "bachelor", "master", "diploma"])]
        education = parse_education(scan, edu_dict)
        conf["education"] = "low" if education else "missing"
    else:
        conf["education"] = "high" if any(e["level"] for e in education) else "medium"
    top = None
    for e in education:
        if e["level"] and (top is None or edu_dict.rank(e["level"]) > edu_dict.rank(top)):
            top = e["level"]

    certs = _bullets(sections.get("certifications", []))
    langs = parse_languages(sections.get("languages", []) or [l for l in lines if re.match(r"\s*languages?\s*:", l, re.I)])
    summary = " ".join(l.strip() for l in sections.get("summary", []) if l.strip())[:1500] or None
    conf["certifications"] = "high" if certs else "missing"
    conf["languages"] = "high" if langs else "missing"

    return {
        "full_name": None, "email": None, "phone": None, "location": None,
        **info,
        "summary": summary,
        "skills": skills,
        "education": education,
        "highest_education": top,
        "experience": [{k: v for k, v in e.items() if k not in ("span",)} for e in entries],
        "total_experience_years": years,
        "experience_source": years_source,
        "certifications": certs[:20],
        "languages": langs,
        "sections": {
            "summary": summary,
            "experience": "\n".join(l for l in exp_lines if l.strip())[:5000] or None,
            "skills": skills_sec[:1500] or None,
            "education": "\n".join(l for l in edu_lines if l.strip())[:1500] or None,
            "projects": "\n".join(l for l in sections.get("projects", []) if l.strip())[:3000] or None,
        },
        "confidence": conf,
    }
