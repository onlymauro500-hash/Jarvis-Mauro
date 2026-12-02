"""Minimal 5-field cron parser (minute hour day-of-month month day-of-week), timezone-aware.

Supports `*`, numbers, lists (`1,15`), ranges (`1-5`) and steps (`*/15`, `9-17/2`).
Day-of-week: 0-7 (0 and 7 = Sunday). If both day-of-month and day-of-week are restricted,
a day matches when EITHER matches (standard Vixie-cron semantics).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

_BOUNDS = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]


class CronError(ValueError):
    pass


def _parse_field(text: str, lo: int, hi: int) -> frozenset[int]:
    values: set[int] = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, step_s = part.split("/", 1)
            if not step_s.isdigit() or int(step_s) == 0:
                raise CronError(f"bad step in {text!r}")
            step = int(step_s)
        if part == "*":
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            if not (a.isdigit() and b.isdigit()):
                raise CronError(f"bad range in {text!r}")
            start, end = int(a), int(b)
        elif part.isdigit():
            start = end = int(part)
            if step != 1:
                end = hi
        else:
            raise CronError(f"bad value {part!r}")
        if not (lo <= start <= end <= hi):
            raise CronError(f"{text!r} out of range {lo}-{hi}")
        values.update(range(start, end + 1, step))
    return frozenset(values)


@dataclass(frozen=True)
class Cron:
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]  # 0=Sunday .. 6=Saturday
    dom_restricted: bool
    dow_restricted: bool

    @classmethod
    def parse(cls, expr: str) -> "Cron":
        fields = expr.split()
        if len(fields) != 5:
            raise CronError("cron needs exactly 5 fields")
        parsed = [_parse_field(f, lo, hi) for f, (lo, hi) in zip(fields, _BOUNDS)]
        weekdays = frozenset(d % 7 for d in parsed[4])
        return cls(parsed[0], parsed[1], parsed[2], parsed[3], weekdays,
                   fields[2] != "*", fields[4] != "*")

    def _day_matches(self, d: datetime) -> bool:
        if d.month not in self.months:
            return False
        dom = d.day in self.days
        dow = (d.isoweekday() % 7) in self.weekdays
        if self.dom_restricted and self.dow_restricted:
            return dom or dow
        return dom and dow

    def next_after(self, after: datetime, tz: str) -> datetime:
        """First fire time strictly after `after` (aware), returned in UTC."""
        zone = ZoneInfo(tz)
        local = after.astimezone(zone).replace(second=0, microsecond=0) + timedelta(minutes=1)
        day = local.replace(hour=0, minute=0)
        for _ in range(366 * 5):
            if self._day_matches(day):
                for h in sorted(self.hours):
                    for m in sorted(self.minutes):
                        # Build wall-clock time, then normalise through UTC to handle DST gaps.
                        cand = datetime(day.year, day.month, day.day, h, m, tzinfo=zone)
                        cand_utc = cand.astimezone(timezone.utc)
                        if cand_utc.astimezone(zone).hour != h:
                            continue  # wall time does not exist (spring-forward gap)
                        if cand >= local:
                            return cand_utc
            day = (day + timedelta(days=1)).replace(hour=0, minute=0)
        raise CronError("cron never fires")
