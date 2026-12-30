"""Read visible text on demand. No persistent index to retain a cleared conversation."""

import unicodedata
from bisect import bisect_right

from sa_spec.models import Json


def folded(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def excerpt(text: str, offset: int) -> str:
    # Find the hit in the original spelling. Compatibility characters before it
    # may expand and accents may combine, changing the position in folded text.
    if len(text) <= 64:
        return text
    start = bisect_right(range(len(text)), offset, key=lambda end: len(folded(text[:end]))) - 1
    left = max(0, start - 10)
    right = min(len(text), left + 64)
    return ("…" if left else "") + text[left:right] + ("…" if right < len(text) else "")


def conversation_hit(turns: list[Json], needle: str) -> Json | None:
    fields = ("user", "answer")
    if any(not isinstance(turn.get(field, ""), str) for turn in turns for field in fields):
        raise ValueError
    # Prefer a person's own words to repeated replies. Keep only one hit per chat.
    for field in fields:
        for number in range(len(turns), 0, -1):
            text = turns[number - 1].get(field, "")
            index = folded(text).find(needle)
            if index >= 0:
                return {"turn": number, "part": field, "snippet": excerpt(text, index)}
    return None
