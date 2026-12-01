"""Render parsed log events as N colored threads braiding across a fixed
terminal width.

Each distinct event source owns one lane in a left-to-right arrangement of
lanes. Rendering an event moves that source's lane one step to the left if
it is not already the left-most lane, drawing a crossing pair of diagonal
characters where its thread passes its neighbor's. Repeated events from the
same handful of active sources steadily walk their lanes toward the left
while quieter sources drift right, so the lanes weave across each other
over the course of a timeline instead of sitting in fixed columns -- that
weave is the "braid".

The output is a plain data structure (a list of ``BraidRow``), not a
curses-painted screen, so the exact rendering can be captured in golden
tests independent of any real terminal. A later milestone is responsible
for blitting these rows onto a curses window using the ``color`` id on
each segment to pick a curses color pair.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .parser import Event

__all__ = ["Segment", "BraidRow", "assign_colors", "braid"]

LANE_WIDTH = 2  # one thread character + one column of spacing
PALETTE_SIZE = 8  # number of distinct non-neutral color ids
NEUTRAL_COLOR = 0

_THREAD_CHAR = "|"
_NODE_CHAR = "*"
_CROSS_LEFT = "\\"
_CROSS_RIGHT = "/"
_ELLIPSIS = "…"


@dataclass(frozen=True)
class Segment:
    """One colored chunk of a rendered row.

    ``color`` is an abstract palette id in ``1..PALETTE_SIZE``, or
    ``NEUTRAL_COLOR`` for spacing and connective thread material that
    doesn't belong to any one source.
    """

    text: str
    color: int


@dataclass(frozen=True)
class BraidRow:
    """A single rendered row: the source event plus its colored segments."""

    event: Event
    segments: tuple[Segment, ...]

    @property
    def plain_text(self) -> str:
        return "".join(segment.text for segment in self.segments)


def assign_colors(sources: Sequence[str]) -> dict[str, int]:
    """Deterministically map each source name to a color id in
    ``1..PALETTE_SIZE`` (0 is reserved for neutral, non-source material).

    Sources are de-duplicated and sorted before assignment, so the mapping
    never depends on the order files were passed in or the order events
    happen to arrive in. Beyond ``PALETTE_SIZE`` distinct sources, colors
    repeat.
    """
    ordered = sorted(set(sources))
    return {source: (index % PALETTE_SIZE) + 1 for index, source in enumerate(ordered)}


def _clip(segments: list[Segment], width: int) -> tuple[Segment, ...]:
    """Trim ``segments`` so their combined text is at most ``width``
    characters, truncating (with an ellipsis) the segment that would
    overflow and dropping anything after it.
    """
    if width <= 0:
        return ()
    clipped: list[Segment] = []
    used = 0
    for segment in segments:
        remaining = width - used
        if remaining <= 0:
            break
        text = segment.text
        if len(text) > remaining:
            text = text[:1] if remaining == 1 else text[: remaining - 1] + _ELLIPSIS
        clipped.append(Segment(text, segment.color))
        used += len(text)
    return tuple(clipped)


def braid(events: Sequence[Event], width: int) -> list[BraidRow]:
    """Render ``events`` as a list of ``BraidRow``\\ s of colored thread
    segments plus a trailing label, each row at most ``width`` characters
    wide.

    Lane order starts as the sorted list of distinct sources across all of
    ``events`` (deterministic regardless of the order events happen to
    arrive in). See the module docstring for how lanes move.
    """
    sources = sorted({event.source for event in events})
    colors = assign_colors(sources)
    order = list(sources)
    lane_count = len(order)
    thread_width = lane_count * LANE_WIDTH

    rows: list[BraidRow] = []
    for event in events:
        idx = order.index(event.source)
        cells: list[tuple[str, int]] = [(" ", NEUTRAL_COLOR)] * thread_width

        if idx > 0:
            left_source = order[idx - 1]
            active_source = order[idx]
            for lane, source in enumerate(order):
                if lane in (idx - 1, idx):
                    continue
                cells[lane * LANE_WIDTH] = (_THREAD_CHAR, colors[source])
            cells[(idx - 1) * LANE_WIDTH] = (_CROSS_LEFT, colors[active_source])
            cells[idx * LANE_WIDTH] = (_CROSS_RIGHT, colors[left_source])
            order[idx - 1], order[idx] = order[idx], order[idx - 1]
            idx -= 1
        else:
            for lane, source in enumerate(order):
                cells[lane * LANE_WIDTH] = (_THREAD_CHAR, colors[source])

        cells[idx * LANE_WIDTH] = (_NODE_CHAR, colors[event.source])

        first_line = event.message.splitlines()[0] if event.message else ""
        label = f"[{event.source}] {first_line}"

        segments = [Segment(char, color) for char, color in cells]
        segments.append(Segment(" ", NEUTRAL_COLOR))
        segments.append(Segment(label, colors[event.source]))

        rows.append(BraidRow(event=event, segments=_clip(segments, width)))

    return rows
