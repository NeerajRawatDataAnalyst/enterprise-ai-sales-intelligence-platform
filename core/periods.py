"""Reporting periods and their comparison periods."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

Comparison = Literal["yoy", "prior"]


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


@dataclass(frozen=True)
class Period:
    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("end date is before start date")
        if (self.end - self.start).days > 1100:
            raise ValueError("period is longer than three years")

    @property
    def whole_months(self) -> bool:
        return self.start.day == 1 and self.end == month_end(self.end)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self, how: Comparison) -> Period:
        """yoy: same dates one year earlier. prior: the period of equal length immediately before."""
        if self.whole_months:
            months = 12 if how == "yoy" else (self.end.year - self.start.year) * 12 + self.end.month - self.start.month + 1
            return Period(add_months(self.start, -months), month_end(add_months(self.end.replace(day=1), -months)))
        if how == "yoy":  # 364 days keeps weekdays aligned
            return Period(self.start - timedelta(days=364), self.end - timedelta(days=364))
        return Period(self.start - timedelta(days=self.days), self.start - timedelta(days=1))
