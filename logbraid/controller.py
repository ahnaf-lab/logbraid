"""Interactive state for the curses TUI.

This holds the two things a user can change while browsing a timeline:
which sources are turned on, and which slice of the rendered rows is
currently scrolled into view. It is kept separate from the actual curses
event loop (see ``tui.py``) so the state transitions driven by key
presses -- scrolling the time window and toggling sources on/off -- can
be exercised by ordinary tests without a real terminal. Only the
constants of the ``curses`` module are used here (plain integers), never
any function that requires an initialized terminal.
"""

from __future__ import annotations

import curses
from pathlib import Path
from typing import Sequence

from .braid import BraidRow, braid
from .exporter import export_to_file
from .parser import Event

__all__ = ["TimelineController"]


class TimelineController:
    """Tracks which sources are active and which rows are in view.

    ``rows()`` is computed over the *entire* filtered timeline so that
    lane assignment in the braid stays stable as the user scrolls --
    only ``visible_rows()`` slices that down to the current window.
    """

    def __init__(self, events: Sequence[Event], window_size: int = 20) -> None:
        self.events: Sequence[Event] = events
        self.window_size: int = window_size
        self.sources: list[str] = sorted({event.source for event in events})
        self.active_sources: set[str] = set(self.sources)
        self.scroll_offset: int = 0

    def _filtered_events(self) -> list[Event]:
        return [event for event in self.events if event.source in self.active_sources]

    def rows(self, width: int) -> list[BraidRow]:
        """Every rendered row for the currently active sources."""
        return braid(self._filtered_events(), width)

    def export(self, path: Path | str) -> int:
        """Write the currently active (filtered) events, in their existing
        chronological order, to ``path`` as one plain unified log file.

        Returns the number of events written, so callers (e.g. the
        status line in the curses browser) can report what happened.
        """
        return export_to_file(self._filtered_events(), path)

    def _max_scroll(self, total_rows: int) -> int:
        return max(0, total_rows - self.window_size)

    def visible_rows(self, width: int) -> list[BraidRow]:
        """The slice of ``rows`` currently scrolled into view.

        Also clamps ``scroll_offset`` into the valid range for the
        current row count, since that range can only be known once the
        active sources and rendering width are both known.
        """
        all_rows = self.rows(width)
        self.scroll_offset = max(0, min(self.scroll_offset, self._max_scroll(len(all_rows))))
        return all_rows[self.scroll_offset : self.scroll_offset + self.window_size]

    def scroll(self, delta: int) -> None:
        """Move the time window by ``delta`` rows (negative scrolls back
        toward older events, positive scrolls forward). The lower bound
        is enforced immediately; the upper bound is enforced lazily by
        ``visible_rows`` since it depends on the rendering width.
        """
        self.scroll_offset = max(0, self.scroll_offset + delta)

    def scroll_to_start(self) -> None:
        self.scroll_offset = 0

    def toggle_source(self, number: int) -> None:
        """Toggle the ``number``-th source (1-indexed, in sorted order).

        Out-of-range numbers are ignored. The last remaining active
        source cannot be turned off, so the view is never empty.
        """
        if number < 1 or number > len(self.sources):
            return
        source = self.sources[number - 1]
        if source in self.active_sources:
            if len(self.active_sources) > 1:
                self.active_sources.discard(source)
        else:
            self.active_sources.add(source)

    def handle_key(self, key: int) -> bool:
        """Apply the effect of one key press.

        Returns ``False`` when the key requests that the application
        quit, ``True`` otherwise.
        """
        if key in (ord("q"), ord("Q")):
            return False
        if key in (curses.KEY_UP, curses.KEY_LEFT):
            self.scroll(-1)
        elif key in (curses.KEY_DOWN, curses.KEY_RIGHT):
            self.scroll(1)
        elif key == curses.KEY_PPAGE:
            self.scroll(-self.window_size)
        elif key == curses.KEY_NPAGE:
            self.scroll(self.window_size)
        elif key == curses.KEY_HOME:
            self.scroll_to_start()
        elif ord("0") <= key <= ord("9"):
            digit = key - ord("0")
            self.toggle_source(10 if digit == 0 else digit)
        return True
