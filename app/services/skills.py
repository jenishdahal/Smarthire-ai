"""Configurable skill dictionary: normalisation, alias resolution, extraction, related groups."""
import json
import re
from functools import lru_cache
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "skills.json"

_KEY_STRIP = re.compile(r"[\s\-_./()]+")


def skill_key(name: str) -> str:
    """Case/punctuation/whitespace-insensitive key. 'Node.js' -> 'nodejs', 'C++' -> 'c++'."""
    return _KEY_STRIP.sub("", (name or "").strip().lower())


class SkillDictionary:
    def __init__(self, data: dict):
        self.ambiguous = {skill_key(s) for s in data.get("ambiguous", [])}
        self.canonical: dict[str, str] = {}  # key -> canonical display name
        self.alias_to_key: dict[str, str] = {}
        for name, aliases in data.get("skills", {}).items():
            k = skill_key(name)
            self.canonical[k] = name
            self.alias_to_key[k] = k
            for a in aliases:
                self.alias_to_key[skill_key(a)] = k
        self.related_groups = [
            {skill_key(s) for s in group if skill_key(s) in self.canonical} for group in data.get("related", [])
        ]
        self.languages = list(data.get("languages", []))
        self._pattern = self._build_pattern(data)

    def _build_pattern(self, data):
        phrases = {}
        for name, aliases in data.get("skills", {}).items():
            k = skill_key(name)
            if k in self.ambiguous:
                continue
            for phrase in [name, *aliases]:
                if skill_key(phrase) in self.ambiguous:
                    continue
                phrases[phrase.lower()] = k
        ordered = sorted(phrases, key=len, reverse=True)
        self._phrase_to_key = phrases
        parts = [re.escape(p).replace(r"\ ", r"\s+") for p in ordered]
        return re.compile(r"(?<![A-Za-z0-9+#])(?:" + "|".join(parts) + r")(?![A-Za-z0-9+#])", re.IGNORECASE)

    # ---- normalisation -------------------------------------------------
    def normalize(self, name: str) -> str | None:
        """Return the canonical display name for a skill/alias (or a cleaned version if unknown)."""
        if not name or not name.strip():
            return None
        key = skill_key(name)
        if not key:
            return None
        canon_key = self.alias_to_key.get(key)
        if canon_key:
            return self.canonical[canon_key]
        return re.sub(r"\s+", " ", name.strip())[:100]

    def normalize_list(self, names) -> list[str]:
        seen, out = set(), []
        for n in names or []:
            c = self.normalize(n)
            if c and skill_key(c) not in seen:
                seen.add(skill_key(c))
                out.append(c)
        return out

    # ---- extraction ----------------------------------------------------
    def extract(self, text: str, skills_section_text: str | None = None) -> list[str]:
        """Find dictionary skills in free text; ambiguous ones only inside an explicit skills section."""
        found: dict[str, str] = {}
        for m in self._pattern.finditer(text or ""):
            phrase = re.sub(r"\s+", " ", m.group(0).lower())
            k = self._phrase_to_key.get(phrase)
            if k:
                found[k] = self.canonical[k]
        if skills_section_text:
            for token in re.split(r"[,;|\n•·●▪\-–/]+", skills_section_text):
                token = token.strip(" \t:.*")
                if not token:
                    continue
                k = self.alias_to_key.get(skill_key(token))
                if k:
                    found.setdefault(k, self.canonical[k])
        return sorted(found.values(), key=str.lower)

    # ---- relations -----------------------------------------------------
    def are_related(self, a: str, b: str) -> bool:
        ka, kb = skill_key(a), skill_key(b)
        if ka == kb:
            return False
        return any(ka in g and kb in g for g in self.related_groups)


@lru_cache(maxsize=4)
def _load(path: str) -> SkillDictionary:
    with open(path, encoding="utf-8") as fh:
        return SkillDictionary(json.load(fh))


def get_skill_dictionary(path: str | None = None) -> SkillDictionary:
    return _load(str(path or DEFAULT_PATH))
