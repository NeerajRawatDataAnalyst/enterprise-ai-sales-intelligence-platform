from __future__ import annotations

from typing import Any


def money(v: float | None) -> str:
    if v is None:
        return "n/a"
    sign, a = "-" if v < 0 else "", abs(v)
    return f"{sign}${a / 1e6:.2f}M" if a >= 1e6 else f"{sign}${a / 1e3:.1f}K" if a >= 1e3 else f"{sign}${a:.0f}"


def pct(v: float | None, signed: bool = False) -> str:
    return "n/a" if v is None else f"{v * 100:{'+' if signed else ''}.1f}%"


def table(headers: list[str], rows: list[list[Any]]) -> str:
    clean = [[str(c).replace("|", "/").replace("\n", " ") for c in r] for r in rows]
    return "\n".join(["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers), *("| " + " | ".join(r) + " |" for r in clean)])
