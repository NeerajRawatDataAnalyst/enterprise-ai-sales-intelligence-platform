"""Checks that figures in an answer exist in the evidence the agent retrieved.

This catches invented or mistyped numbers. It cannot tell whether a real figure is described
correctly, so the interface always shows the evidence next to the answer.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "b": 1e9, "billion": 1e9}
_NUMBER = re.compile(r"(?<![\w.,/-])(?P<cur>[$€£])?\s?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?(?P<unit>%|percent(?:age points?)?|pp\b|points?\b|million\b|thousand\b|billion\b|bn\b|[kKmMbB]\b)?(?![\w])", re.I)
_IGNORE = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b|\b[A-Z]{1,3}\d{3,}\b|\bQ[1-4]\b|^\s*\d+[.)]\s|\b\d{1,2}(?=\s(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b)", re.M)


@dataclass
class Grounding:
    checked: int = 0
    unsupported: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.unsupported


def _walk(v: Any) -> Iterator[Any]:
    if isinstance(v, dict):
        for x in v.values():
            yield from _walk(x)
    elif isinstance(v, (list, tuple)):
        yield float(len(v))  # "the six products listed"
        for x in v:
            yield from _walk(x)
    else:
        yield v


def check(answer: str, evidence: list[Any], question: str = "") -> Grounding:
    values = list(_walk(evidence))
    numbers = [abs(float(v)) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    # Names such as "Select 079" carry digits that are not claims.
    names = sorted({v for v in values if isinstance(v, str) and len(v) > 3 and any(c.isdigit() for c in v)}, key=len, reverse=True)
    text = answer.replace("−", "-").replace("–", " - ")
    for n in names:
        text = text.replace(n, " ")
    text = re.sub(r"(?<![\w])[-+](?=[$€£]?\d)", "", _IGNORE.sub(" ", text))
    asked = {float(m["num"].replace(",", "")) for m in _NUMBER.finditer(question)}
    out = Grounding()
    for m in _NUMBER.finditer(text):
        raw, unit = m["num"].replace(",", ""), (m["unit"] or "").lower()
        value = float(raw)
        plain = not unit and not m["cur"] and "." not in raw
        if plain and (value <= 31 or 2000 <= value <= 2100):  # counts, days and years
            continue
        if value in asked:
            continue
        percent = unit.startswith(("%", "percent", "pp", "point"))
        scale = 0.01 if percent else _SCALE.get(unit, 1.0)
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        tolerance = 0.501 * 10**-decimals * scale + 1e-9
        out.checked += 1
        if not any(abs(n - value * scale) <= tolerance for n in numbers):
            out.unsupported.append(m.group().strip())
    return out
