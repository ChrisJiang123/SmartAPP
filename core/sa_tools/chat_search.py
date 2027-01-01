"""Read visible text on demand. No persistent index to retain a cleared conversation."""

import unicodedata
from bisect import bisect_right

from sa_spec.models import Json


def folded(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def span(text: str, index: int, stop: int) -> tuple[int, int]:
    # Offsets in a folded string cannot be used to slice the original. A single
    # compatibility character may even contain the end of the match.
    if text.isascii():
        return index, stop

    def width(end: int) -> int:
        return len(folded(text[:end]))

    boundaries = range(len(text) + 1)
    start = bisect_right(boundaries, index, key=width) - 1
    end = bisect_right(boundaries, stop, key=width) - 1
    if width(end) < stop:
        end += 1
    return start, end


def excerpt(text: str, start: int, end: int) -> tuple[str, int]:
    if len(text) <= 64:
        return text, start
    left = max(0, start - 10)
    # Keep the usual amount of context, but never truncate the matched
    # identifier. The leading ellipsis occupies a code point of its own.
    right = min(len(text), max(left + 64, end))
    prefix = "…" if left else ""
    snippet = prefix + text[left:right] + ("…" if right < len(text) else "")
    return snippet, len(prefix) + start - left


def conversation_hit(turns: list[Json], needle: str, *, locate: bool = False) -> Json | None:
    fields = ("user", "answer")
    if any(not isinstance(turn.get(field, ""), str) for turn in turns for field in fields):
        raise ValueError
    # Prefer a person's own words to repeated replies. Keep only one hit per chat.
    for field in fields:
        for number in range(len(turns), 0, -1):
            text = turns[number - 1].get(field, "")
            index = folded(text).find(needle)
            if index >= 0:
                start, end = span(text, index, index + len(needle))
                snippet, pos = excerpt(text, start, end)
                result: Json = {"turn": number, "part": field, "snippet": snippet}
                if locate and needle in folded(text[start:end]):
                    result["offsets"] = [start, end]
                    result["snippetOffsets"] = [pos, pos + end - start]
                return result
    return None
