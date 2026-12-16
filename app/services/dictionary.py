"""Configurable skill and education dictionaries (config/skills.json, config/education.json)."""
import json
import re
from functools import lru_cache

_PUNCT = re.compile(r"[^\w\s+#./&-]")
_WS = re.compile(r"\s+")


def clean_token(text: str) -> str:
    """Lower-case, strip punctuation (keeps + # . / & -) and collapse whitespace."""
    text = _PUNCT.sub(" ", (text or "").lower())
    return _WS.sub(" ", text).strip(" .-/")


class SkillDictionary:
    def __init__(self, path: str):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.canonical = {}        # clean alias -> canonical name
        self.category = {}         # canonical -> category
        self.names = []
        self.strict = {clean_token(n) for n in data.get("strict_names", [])}
        for s in data["skills"]:
            name = s["name"]
            self.names.append(name)
            self.category[name] = s["category"]
            for alias in [name] + s.get("aliases", []):
                self.canonical[clean_token(alias)] = name
        self.groups = [set(g) for g in data.get("related_groups", [])]
        self._patterns = []
        for alias, name in sorted(self.canonical.items(), key=lambda kv: -len(kv[0])):
            if alias in self.strict:
                continue
            esc = re.escape(alias).replace(r"\ ", r"[\s-]+")
            self._patterns.append((re.compile(rf"(?<![A-Za-z0-9+#]){esc}(?![A-Za-z0-9+#])", re.I), name, alias))

    def normalize(self, skill: str):
        """Map a free-text skill to its canonical name, or the cleaned text title-cased if unknown."""
        c = clean_token(skill)
        if not c:
            return None
        return self.canonical.get(c, skill.strip() if skill.strip().isupper() else c.title() if c.islower() else skill.strip())

    def normalize_list(self, skills):
        out, seen = [], set()
        for s in skills or []:
            n = self.normalize(s)
            if n and n.lower() not in seen:
                seen.add(n.lower())
                out.append(n)
        return out

    def extract(self, text: str, strict_text: str = ""):
        """Find known skills in text. Ambiguous short names (R, Go...) are only accepted from
        an explicit skills-section (strict_text) as exact-case tokens."""
        found, seen = [], set()
        masked = text or ""
        for pat, name, alias in self._patterns:
            if name in seen:
                continue
            if pat.search(masked):
                seen.add(name)
                found.append(name)
        if strict_text:
            tokens = [t.strip() for t in re.split(r"[,;|•\n/·]+", strict_text)]
            for t in tokens:
                if clean_token(t) in self.strict and t.strip() in self.canonical.values():
                    n = self.canonical[clean_token(t)]
                    if n not in seen:
                        seen.add(n); found.append(n)
        return found

    def related(self, skill_a: str, skill_b: str) -> bool:
        return any(skill_a in g and skill_b in g for g in self.groups)

    def related_to(self, skill: str, pool):
        pool_set = set(pool)
        for g in self.groups:
            if skill in g:
                hit = (g & pool_set) - {skill}
                if hit:
                    return sorted(hit)
        return []


class EducationDictionary:
    def __init__(self, path: str):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.levels = {l["key"]: l for l in data["levels"]}
        self.fields = data["fields"]
        self.institution_words = data["institution_words"]
        self._alias_re = []
        for l in sorted(data["levels"], key=lambda x: -x["rank"]):
            for a in l["aliases"]:
                esc = re.escape(a)
                self._alias_re.append((re.compile(rf"(?<![A-Za-z0-9]){esc}(?![A-Za-z0-9])", re.I), l["key"], a))

    def rank(self, key):
        return self.levels[key]["rank"] if key in self.levels else 0

    def label(self, key):
        return self.levels[key]["label"] if key in self.levels else "Unknown"

    def detect_level(self, text: str):
        """Return the highest education level key found in text, or None.
        Upper-case aliases (BE, MA, MS ...) must match in exact case to avoid false positives."""
        best = None
        for pat, key, alias in self._alias_re:
            if alias.isupper():
                ok = re.search(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", text) is not None
            else:
                ok = pat.search(text) is not None
            if ok and (best is None or self.rank(key) > self.rank(best)):
                best = key
        return best

    def detect_fields(self, text: str):
        """All distinct fields of study mentioned (used to avoid enforcing an ambiguous 'A, B or C' requirement)."""
        t = text.lower()
        return [f for f, words in self.fields.items()
                if any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", t) for w in words)]

    def detect_field(self, text: str):
        t = text.lower()
        best, blen = None, 0
        for field, words in self.fields.items():
            for w in words:
                if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", t) and len(w) > blen:
                    best, blen = field, len(w)
        return best


@lru_cache(maxsize=4)
def get_skill_dictionary(path: str) -> SkillDictionary:
    return SkillDictionary(path)


@lru_cache(maxsize=4)
def get_education_dictionary(path: str) -> EducationDictionary:
    return EducationDictionary(path)


def skills_dict() -> SkillDictionary:
    from flask import current_app
    return get_skill_dictionary(current_app.config["SKILLS_FILE"])


def edu_dict() -> EducationDictionary:
    from flask import current_app
    return get_education_dictionary(current_app.config["EDUCATION_FILE"])
