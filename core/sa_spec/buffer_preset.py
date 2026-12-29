"""Explicit delegation and the radius supplied by the archived buffer template."""

import re
import unicodedata

from sa_spec import zh

# Archived buffer template, metres. Only applied when the radius is delegated.
BUFFER_PRESET = 300.0
_DELEGATE = r"(?:由|请)?你(?:来)?定"
_RADIUS = r"(?:缓冲(?:区的?)?)?(?:半径|距离)"
REQUEST_PRESET = re.compile(rf"(?:{_RADIUS}:?{_DELEGATE}|{_DELEGATE}{_RADIUS})")


def _normalized(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).split())


def delegation_clause(text: str) -> str | None:
    """Keep original spacing and punctuation inside a complete authorization."""
    clauses = []
    for part in re.split("[，,\\n]", text):
        quote = part.strip().strip("。！？!?").strip()
        normal = _normalized(quote)
        if REQUEST_PRESET.fullmatch(normal) or normal == _normalized(zh.PRESET_OPTION):
            clauses.append(quote)
    return clauses[0] if len(clauses) == 1 else None
