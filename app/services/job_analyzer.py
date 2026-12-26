"""Job-description analysis: extracts required/preferred skills, minimum experience, education and
certifications. Rules are conservative: a skill is only 'required' when the text supports it
(requirement section or explicit cue). Everything is returned with evidence and is editable."""
import re


REQ_HEAD = re.compile(r"^(?:key\s+)?(requirements?|required(?:\s+(?:skills|qualifications))?|qualifications?|must[- ]have|what you(?:'|’)ll need|"
                      r"what we(?:'|’)re looking for|minimum qualifications|essential(?:\s+skills)?|skills(?:\s+required)?)\s*:?$", re.I)
PREF_HEAD = re.compile(r"^(preferred(?:\s+(?:skills|qualifications))?|nice[- ]to[- ]have|bonus(?:\s+points)?|good to have|desirable|plus(?:es)?|"
                       r"additional\s+skills)\s*:?$", re.I)
OTHER_HEAD = re.compile(r"^(responsibilit(?:y|ies)|about(?:\s+(?:us|the\s+role|the\s+job))?|overview|job\s+summary|what you(?:'|’)ll do|duties|benefits|we offer|perks)\s*:?$", re.I)
REQ_CUE = re.compile(r"\b(required|must|proficien\w+|strong|solid|hands-on|experience (?:with|in)|knowledge of|expertise in|ability to|skilled in)\b", re.I)
PREF_CUE = re.compile(r"\b(preferred|nice to have|bonus|plus|desirable|good to have|advantage|familiarity with|is a plus|would be a plus)\b", re.I)
EXP_RE = re.compile(r"(?:at\s+least|minimum(?:\s+of)?|min\.?|over|more\s+than)?\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:-\s*\d+\s*)?(?:years?|yrs?)(?:\s+of)?\s+(?:(?:relevant|professional|hands-on|work|industry|practical|prior)\s+)?(?:experience|exp)", re.I)
EXP_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ten": 10}
EXP_WORD_RE = re.compile(r"\b(one|two|three|four|five|six|seven|eight|ten)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:\w+\s+)?experience", re.I)
CERT_RE = re.compile(r"\b(certif\w+|licen[sc]e\w*)\b", re.I)
FIELD_RE = re.compile(r"\b(?:in|of)\s+([A-Z][A-Za-z&/ ]{3,60}?)(?:\s+or\s+|\s+and\s+|,|\.|;|\(|$)")


def _split_sections(lines):
    cur, buckets = "unlabeled", {"required": [], "preferred": [], "other": [], "unlabeled": []}
    for l in lines:
        s = l.strip()
        if not s:
            continue
        head = s.rstrip(":").strip()
        if len(head) <= 45 and (REQ_HEAD.match(head) or PREF_HEAD.match(head) or OTHER_HEAD.match(head)):
            cur = "required" if REQ_HEAD.match(head) else "preferred" if PREF_HEAD.match(head) else "other"
            continue
        buckets[cur].append(s)
    return buckets


DEGREE_PHRASE = re.compile(r"\b(?:bachelor|master|degree|diploma|ph\.?d)(?:'s|’s)?(?:\s+degree)?\s+(?:in|of)\s+"
                           r"[^.;\n]*?(?=$|[.;\n]|\bwith\b|\bplus\b|\bexperience\b)", re.I)


def _without_degree(line):
    """A field of study ("degree in Statistics") is not a required skill."""
    return DEGREE_PHRASE.sub(" ", line)


def analyze_job(description: str, skill_dict, edu_dict, title: str = ""):
    desc = description or ""
    lines = desc.replace("\r", "\n").split("\n")
    sec = _split_sections(lines)
    required, preferred, evidence = [], [], {}

    def add(lst, skill, why):
        if skill not in required and skill not in preferred:
            lst.append(skill)
            evidence[skill] = why

    # 1) requirement / preferred sections
    for l in sec["required"]:
        pref_line = bool(PREF_CUE.search(l))
        for sk in skill_dict.extract(_without_degree(l), strict_text=_without_degree(l)):
            add(preferred if pref_line else required, sk, f"'{l[:110]}'")
    for l in sec["preferred"]:
        for sk in skill_dict.extract(_without_degree(l), strict_text=_without_degree(l)):
            add(preferred, sk, f"preferred section: '{l[:110]}'")
    # 2) any other line: only explicit cues promote a skill; otherwise it is merely 'mentioned' (preferred, not mandatory)
    for l in sec["unlabeled"] + sec["other"]:
        for sk in skill_dict.extract(_without_degree(l), strict_text=""):
            if PREF_CUE.search(l):
                add(preferred, sk, f"'{l[:110]}'")
            elif sec["required"] == [] and REQ_CUE.search(l) and l in sec["unlabeled"]:
                add(required, sk, f"cue in '{l[:110]}'")
            else:
                add(preferred, sk, f"mentioned (not marked as required): '{l[:110]}'")
    if title:
        for sk in skill_dict.extract(title):
            if sk not in required and sk not in preferred:
                add(required, sk, "named in job title")

    # experience
    min_years, exp_ev = None, None
    for l in lines:
        m = EXP_RE.search(l) or None
        if m:
            min_years, exp_ev = float(m.group(1)), l.strip()[:120]
            break
        w = EXP_WORD_RE.search(l)
        if w:
            min_years, exp_ev = float(EXP_WORDS[w.group(1).lower()]), l.strip()[:120]
            break

    # education
    level, field, edu_ev = None, None, None
    for l in lines:
        if re.search(r"degree|bachelor|master|diploma|phd|doctorate|graduate|b\.?sc|m\.?sc|mca|bca|b\.?tech|m\.?tech|education", l, re.I):
            lv = edu_dict.detect_level(l)
            if lv:
                level, edu_ev = lv, l.strip()[:140]
                fields = edu_dict.detect_fields(l)
                field = fields[0] if len(fields) == 1 else None  # ambiguous alternatives are not enforced
                break

    certs = []
    for l in lines:
        if CERT_RE.search(l) and re.search(r"required|must|need|hold|possess", l, re.I):
            certs.append(re.sub(r"^[\s•\-\*]+", "", l).strip()[:160])
    return {
        "required_skills": required, "preferred_skills": preferred,
        "min_experience_years": min_years, "education_level": level, "education_field": field,
        "certifications": certs[:5],
        "evidence": {"skills": evidence, "experience": exp_ev, "education": edu_ev},
        "notes": ["Skills not marked as required are listed as preferred - review before matching.",
                  "Experience/education are only set when explicitly stated in the description."],
    }
