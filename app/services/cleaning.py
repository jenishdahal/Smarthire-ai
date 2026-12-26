"""Text cleaning and normalisation shared by the resume parser and the data pipeline."""
import re
import textwrap
import unicodedata

MAX_TEXT_CHARS = 50_000   # far longer than any real resume
MAX_LINE_CHARS = 500      # bounds the cost of the parser's regular expressions

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_CONTACT = [re.compile(p, re.I) for p in (
    r"[A-Z0-9._%+-]{1,64}@[A-Z0-9.-]{1,190}\.[A-Z]{2,24}",    # e-mail
    r"(?:https?://|www\.)\S+",                                 # links
    r"(?<!\w)\+?\d(?:[\s().-]?\d){8,14}(?!\w)",                # phone numbers
    r"\*{3,}",                                                 # masks left by anonymisation
)]


def normalize_text(text: str, limit: int = MAX_TEXT_CHARS) -> str:
    """Unicode NFKC, control characters removed, spaces collapsed, long lines wrapped, length capped."""
    text = unicodedata.normalize("NFKC", (text or "")[:limit]).replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub(" ", text)
    out = []
    for line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if len(line) > MAX_LINE_CHARS:
            out.extend(textwrap.wrap(line, MAX_LINE_CHARS, break_on_hyphens=False))
        elif line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()[:limit]


def remove_contact_details(text: str) -> str:
    """Strip e-mail addresses, links and phone numbers (used before evaluation)."""
    for pattern in _CONTACT:
        text = pattern.sub(" ", text)
    return text
