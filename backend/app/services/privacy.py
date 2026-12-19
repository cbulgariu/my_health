"""Remove personal data from everything that is sent to an online model.

This is pseudonymization, not anonymization: it removes what identifies the person *inside the
text* (name, ID numbers, contact data, header lines of a lab report). It cannot hide that a
request comes from your account at the provider, and values + dates + laboratory could in
theory be matched with information from elsewhere.

Used only for the online mode. The local model never leaves this computer and sees the raw text.
"""

import re
import unicodedata
from dataclasses import dataclass, field

# Romanian letters have several spellings (ș / ş, ț / ţ, ă / â...), and reports are often
# written in capitals without diacritics. Every letter becomes a class that accepts all of them.
_VARIANTS = {
    "a": "aăâáàä", "i": "iîíì", "s": "sșşś", "t": "tțţ", "e": "eéè", "o": "oóö", "u": "uúüù", "c": "cç",
}

# A line of a report that starts with one of these labels is about the person: dropped whole.
_IDENTITY_LINE = re.compile(
    r"^\s*(pacient|nume|prenume|cnp|cod pacient|id pacient|data nasterii|nascut|nascuta|sex|varsta|"
    r"adresa|domiciliu|telefon|tel\b|e-?mail|nr\.? ?(fisa|proba|comanda|cerere)|cod (proba|comanda|bare))\b",
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\d.,])(?:\+?40|0)[ .-]?7(?:[ .-]?\d){8}(?!\d)")
_CNP = re.compile(r"(?<!\d)[1-8]\d{12}(?!\d)")
_LONG_NUMBER = re.compile(r"(?<![\d.,])\d{8,}(?![\d])")  # order numbers, barcodes, patient ids


def fold(text: str) -> str:
    """Lowercase and strip accents (only for *detecting* things; the text itself is not changed)."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _loose(word: str) -> str:
    return "".join(f"[{_VARIANTS[c]}]" if c in _VARIANTS else re.escape(c) for c in fold(word))


def _name_patterns(phrases: list[str]) -> list[re.Pattern]:
    """One pattern per phrase and per word of it (>= 3 letters), longest first."""
    words: set[str] = set()
    for phrase in phrases:
        words.add(phrase.strip())
        words.update(w for w in re.split(r"[\s,.;_-]+", phrase) if len(fold(w)) >= 3)
    return [
        re.compile(rf"(?<!\w){_loose(w).replace(r'\ ', r'\s+')}(?!\w)", re.IGNORECASE)
        for w in sorted((w for w in words if w), key=len, reverse=True)
    ]


@dataclass
class Redactor:
    names: list[str] = field(default_factory=list)
    terms: list[str] = field(default_factory=list)
    _patterns: list[re.Pattern] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._patterns = _name_patterns(self.names) + [
            re.compile(re.escape(t), re.IGNORECASE) for t in sorted(self.terms, key=len, reverse=True) if t
        ]

    @property
    def has_identity(self) -> bool:
        """False when nothing is known about the person: redaction would not remove their name."""
        return bool(self.names)

    def clean(self, text: str) -> str:
        kept = [ln for ln in text.splitlines(keepends=True) if not _IDENTITY_LINE.match(fold(ln))]
        text = "".join(kept)
        for pattern in self._patterns:
            text = pattern.sub("[NUME]", text)
        text = _EMAIL.sub("[EMAIL]", text)
        text = _PHONE.sub("[TELEFON]", text)
        text = _CNP.sub("[CNP]", text)
        return _LONG_NUMBER.sub("[COD]", text)

    def clean_messages(self, messages: list[dict]) -> list[dict]:
        """A copy of the conversation with every text cleaned. The system prompt is ours: kept."""
        cleaned = []
        for m in messages:
            m = dict(m)
            if m.get("role") != "system" and isinstance(m.get("content"), str):
                m["content"] = self.clean(m["content"])
            cleaned.append(m)
        return cleaned


def names_from_email(email: str) -> list[str]:
    """Name hints in the account email ("ion.popescu@x.ro" -> "ion", "popescu"). Used locally only."""
    local = email.split("@")[0]
    return [w for w in re.split(r"[^a-zA-Z]+", local) if len(w) >= 4]
