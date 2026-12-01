"""Follow growing log files and turn newly appended lines into events.

This is the live counterpart to ``parser.parse_file``: instead of reading a
file once from start to finish, a ``FileTailer`` remembers how far into the
file it has already read and, on each call to ``poll``, returns only the
events produced by whatever has been appended since the last call -- the
same thing ``tail -f`` shows you, but turned into ``Event`` objects instead
of raw text.

Continuation lines (e.g. a stack trace with no timestamp of its own) are
handled the same way ``parse_file`` handles them, except the event they
attach to may have already been returned by an earlier ``poll`` call. To
let a caller that has already appended that event to its own timeline
*amend* it in place rather than duplicate it, each produced event is
wrapped in a ``TailedEvent`` that says whether it is brand new or an
amendment to the most recently produced event for that source.

A line is only consumed once a trailing newline for it has arrived; a
line still being written is left for the next ``poll``. If a file shrinks
since the last poll (truncated, or replaced outright by log rotation),
tailing restarts from the beginning of the new content.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

from .parser import Event, parse_line

__all__ = ["TailedEvent", "FileTailer", "MultiTailer"]


@dataclass(frozen=True)
class TailedEvent:
    """One event produced by a tailer, plus how the caller should merge it.

    ``is_amendment`` is ``True`` when this event is a continuation line
    folded into the most recently produced event for ``event.source`` --
    the caller should replace the previous event it stored for that
    source with this one rather than append a new row. It is ``False``
    for an ordinary new event, which the caller should append.
    """

    event: Event
    is_amendment: bool


class FileTailer:
    """Incrementally reads newly appended lines from one growing log file."""

    def __init__(
        self,
        path: Path | str,
        source: Optional[str] = None,
        *,
        reference_year: Optional[int] = None,
        start_at_end: bool = False,
    ) -> None:
        self.path = Path(path)
        self.source = source if source is not None else self.path.name
        self.reference_year = reference_year
        self._offset = 0
        if start_at_end:
            try:
                self._offset = self.path.stat().st_size
            except FileNotFoundError:
                pass
        self._line_no = 0
        self._last_event: Optional[Event] = None

    def poll(self) -> list[TailedEvent]:
        """Return events parsed from whatever is newly appended, if any.

        Returns an empty list if the file is missing, unchanged, or its
        only new content so far is an incomplete (not yet newline
        terminated) line.
        """
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return []

        if size < self._offset:
            self._offset = 0
            self._line_no = 0
            self._last_event = None

        if size == self._offset:
            return []

        with self.path.open("rb") as handle:
            handle.seek(self._offset)
            chunk = handle.read()

        newline_at = chunk.rfind(b"\n")
        if newline_at == -1:
            return []
        complete, chunk = chunk[: newline_at + 1], chunk[newline_at + 1 :]
        self._offset += len(complete)

        year = (
            self.reference_year
            if self.reference_year is not None
            else _current_year()
        )
        tailed: list[TailedEvent] = []
        for raw_line in complete.decode("utf-8", errors="replace").splitlines():
            if not raw_line.strip():
                continue
            self._line_no += 1
            event = parse_line(
                raw_line, line_no=self._line_no, source=self.source, reference_year=year
            )
            if event is not None:
                self._last_event = event
                tailed.append(TailedEvent(event, is_amendment=False))
            elif self._last_event is not None:
                merged = Event(
                    timestamp=self._last_event.timestamp,
                    source=self._last_event.source,
                    message=f"{self._last_event.message}\n{raw_line}",
                    line_no=self._last_event.line_no,
                )
                self._last_event = merged
                tailed.append(TailedEvent(merged, is_amendment=True))
        return tailed


class MultiTailer:
    """Follows several growing log files as one combined source of events."""

    def __init__(
        self,
        paths: Sequence[Path | str],
        *,
        reference_year: Optional[int] = None,
        start_at_end: bool = False,
    ) -> None:
        self._tailers = [
            FileTailer(path, reference_year=reference_year, start_at_end=start_at_end)
            for path in paths
        ]

    @property
    def sources(self) -> list[str]:
        return [tailer.source for tailer in self._tailers]

    def poll(self) -> list[TailedEvent]:
        """Poll every underlying file and return their new events, merged
        in roughly chronological order (sorted by timestamp within this
        batch; each source's own relative order is always preserved).
        """
        batch: list[TailedEvent] = []
        for tailer in self._tailers:
            batch.extend(tailer.poll())
        batch.sort(key=lambda tailed: tailed.event.timestamp)
        return batch


def _current_year() -> int:
    from datetime import datetime

    return datetime.now().year
