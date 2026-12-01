"""Parse timestamped log lines in several common formats into a single,
source-tagged, chronologically sorted list of events.

Supported timestamp formats (matched at the start of each line):
  - ISO 8601:        2024-01-31T13:45:02.123Z  /  2024-01-31 13:45:02,123
  - syslog (RFC3164): Jan 31 13:45:02  (no year; a reference year is assumed)
  - Apache/nginx:    [31/Jan/2024:13:45:02 -0700]
  - Unix epoch:      1706708702  or  1706708702.123

Lines that carry no recognizable timestamp are treated as continuations of
the previous event (for example a stack trace printed under a log line) and
are appended to that event's message. A line with no timestamp and no prior
event in the same source is dropped.

All timestamps are normalized to timezone-aware UTC ``datetime`` objects so
that events from different sources and formats can be compared and sorted
directly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional

__all__ = ["Event", "parse_line", "parse_file", "parse_files"]


@dataclass(frozen=True)
class Event:
    """A single log event, tagged with the source it came from."""

    timestamp: datetime
    source: str
    message: str
    line_no: int


_MONTH_ABBR = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}

_ISO_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:[.,](\d+))?"
    r"(Z|[+-]\d{2}:?\d{2})?"
)
_SYSLOG_RE = re.compile(
    r"^([A-Za-z]{3})\s+(\d{1,2})\s+(\d{2}):(\d{2}):(\d{2})"
)
_APACHE_RE = re.compile(
    r"^\[(\d{2})/([A-Za-z]{3})/(\d{4}):(\d{2}):(\d{2}):(\d{2})\s([+-]\d{4})\]"
)
_EPOCH_RE = re.compile(r"^(\d{10})(?:\.(\d+))?\b")


def _tz_offset_to_timedelta(offset: str) -> timedelta:
    sign = 1 if offset[0] == "+" else -1
    digits = offset[1:].replace(":", "")
    hours = int(digits[:2])
    minutes = int(digits[2:4]) if len(digits) >= 4 else 0
    return sign * timedelta(hours=hours, minutes=minutes)


def _parse_iso(line: str) -> Optional[tuple[datetime, int]]:
    match = _ISO_RE.match(line)
    if not match:
        return None
    year, month, day, hour, minute, second, frac, tz = match.groups()
    dt = datetime(
        int(year), int(month), int(day), int(hour), int(minute), int(second)
    )
    if frac:
        dt = dt.replace(microsecond=int(frac.ljust(6, "0")[:6]))
    if tz and tz != "Z":
        dt = dt.replace(tzinfo=timezone(_tz_offset_to_timedelta(tz)))
        dt = dt.astimezone(timezone.utc)
    else:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt, match.end()


def _parse_syslog(line: str, reference_year: int) -> Optional[tuple[datetime, int]]:
    match = _SYSLOG_RE.match(line)
    if not match:
        return None
    month_abbr, day, hour, minute, second = match.groups()
    month = _MONTH_ABBR.get(month_abbr.title())
    if month is None:
        return None
    dt = datetime(
        reference_year, month, int(day), int(hour), int(minute), int(second),
        tzinfo=timezone.utc,
    )
    return dt, match.end()


def _parse_apache(line: str) -> Optional[tuple[datetime, int]]:
    match = _APACHE_RE.match(line)
    if not match:
        return None
    day, month_abbr, year, hour, minute, second, tz = match.groups()
    month = _MONTH_ABBR.get(month_abbr.title())
    if month is None:
        return None
    dt = datetime(int(year), month, int(day), int(hour), int(minute), int(second))
    dt = dt.replace(tzinfo=timezone(_tz_offset_to_timedelta(tz)))
    dt = dt.astimezone(timezone.utc)
    return dt, match.end()


def _parse_epoch(line: str) -> Optional[tuple[datetime, int]]:
    match = _EPOCH_RE.match(line)
    if not match:
        return None
    seconds, frac = match.groups()
    dt = datetime.fromtimestamp(int(seconds), tz=timezone.utc)
    if frac:
        dt = dt.replace(microsecond=int(frac.ljust(6, "0")[:6]))
    return dt, match.end()


def _parse_timestamp(
    line: str, reference_year: int
) -> Optional[tuple[datetime, int]]:
    for parser in (_parse_iso, _parse_apache, _parse_epoch):
        result = parser(line)
        if result is not None:
            return result
    return _parse_syslog(line, reference_year)


def parse_line(
    line: str,
    *,
    line_no: int,
    source: str,
    reference_year: Optional[int] = None,
) -> Optional[Event]:
    """Parse a single log line into an ``Event``.

    Returns ``None`` if the line carries no recognizable timestamp (the
    caller is responsible for deciding what to do with such lines, e.g.
    treating them as a continuation of the previous event).
    """
    year = reference_year if reference_year is not None else datetime.now().year
    stripped = line.rstrip("\n")
    result = _parse_timestamp(stripped, year)
    if result is None:
        return None
    timestamp, consumed = result
    message = stripped[consumed:].lstrip(": ").strip()
    return Event(timestamp=timestamp, source=source, message=message, line_no=line_no)


def parse_file(
    path: Path | str,
    source: Optional[str] = None,
    *,
    reference_year: Optional[int] = None,
) -> list[Event]:
    """Parse every line of a single log file into a list of ``Event``\\ s.

    Lines without a recognizable timestamp are appended to the message of
    the most recent event from this file (e.g. multi-line stack traces).
    """
    path = Path(path)
    tag = source if source is not None else path.name
    events: list[Event] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            if not raw_line.strip():
                continue
            event = parse_line(
                raw_line, line_no=line_no, source=tag, reference_year=reference_year
            )
            if event is not None:
                events.append(event)
            elif events:
                previous = events[-1]
                merged_message = f"{previous.message}\n{raw_line.rstrip(chr(10))}"
                events[-1] = Event(
                    timestamp=previous.timestamp,
                    source=previous.source,
                    message=merged_message,
                    line_no=previous.line_no,
                )
    return events


def parse_files(
    paths: Iterable[Path | str], *, reference_year: Optional[int] = None
) -> list[Event]:
    """Parse several log files and merge their events into one list sorted
    by timestamp. Each file is tagged with its own filename as the source.
    """
    all_events: list[Event] = []
    for path in paths:
        all_events.extend(parse_file(path, reference_year=reference_year))
    all_events.sort(key=lambda event: event.timestamp)
    return all_events
