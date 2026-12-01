"""The curses event loop: paints the current window of braided rows onto
the terminal and feeds key presses into a ``TimelineController``.

This module is intentionally thin. All of the state transitions a key
press can trigger -- scrolling the time window, toggling sources on and
off -- live in ``controller.py``, where they are plain data manipulation
and can be unit tested without a real terminal. This module only does
the curses-specific work of drawing characters and colors and reading
keys, which requires an actual terminal and so is exercised manually
rather than by the automated test suite.
"""

from __future__ import annotations

import argparse
import curses
from typing import Sequence

from .braid import PALETTE_SIZE
from .controller import TimelineController
from .parser import parse_files

__all__ = ["run_interactive", "main"]

_EXPORT_PATH = "logbraid-export.log"

_PALETTE = [
    curses.COLOR_RED,
    curses.COLOR_GREEN,
    curses.COLOR_YELLOW,
    curses.COLOR_BLUE,
    curses.COLOR_MAGENTA,
    curses.COLOR_CYAN,
    curses.COLOR_WHITE,
    curses.COLOR_RED,
]


def _init_colors() -> None:
    curses.start_color()
    try:
        curses.use_default_colors()
        background = -1
    except curses.error:
        background = curses.COLOR_BLACK
    for pair_id, color in enumerate(_PALETTE, start=1):
        curses.init_pair(pair_id, color, background)


def _color_attr(color_id: int) -> int:
    if color_id <= 0:
        return 0
    return curses.color_pair(((color_id - 1) % PALETTE_SIZE) + 1)


def _status_line(controller: TimelineController) -> str:
    toggles = " ".join(
        f"[{number}{'*' if source in controller.active_sources else ' '}]{source}"
        for number, source in enumerate(controller.sources, start=1)
    )
    return f"arrows: scroll  1-9: toggle source  e: export  q: quit   {toggles}"


def _draw(stdscr, controller: TimelineController, message: str | None = None) -> None:
    height, width = stdscr.getmaxyx()
    controller.window_size = max(1, height - 1)
    stdscr.erase()

    rows = controller.visible_rows(max(0, width))
    for y, row in enumerate(rows):
        x = 0
        for segment in row.segments:
            if not segment.text:
                continue
            try:
                stdscr.addstr(y, x, segment.text, _color_attr(segment.color))
            except curses.error:
                pass
            x += len(segment.text)

    status = (message if message is not None else _status_line(controller))
    status = status[: max(0, width - 1)]
    try:
        stdscr.addstr(height - 1, 0, status, curses.A_REVERSE)
    except curses.error:
        pass
    stdscr.refresh()


def _loop(stdscr, controller: TimelineController) -> None:
    curses.curs_set(0)
    _init_colors()
    stdscr.keypad(True)
    message: str | None = None
    while True:
        _draw(stdscr, controller, message)
        message = None
        key = stdscr.getch()
        if key in (ord("e"), ord("E")):
            count = controller.export(_EXPORT_PATH)
            message = f"exported {count} events to {_EXPORT_PATH}"
            continue
        if not controller.handle_key(key):
            break


def run_interactive(logfiles: Sequence[str]) -> int:
    """Parse ``logfiles`` and launch the curses browser over the result."""
    events = parse_files(logfiles)
    controller = TimelineController(events)
    curses.wrapper(_loop, controller)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="logbraid-tui",
        description="Interactively browse a braided timeline of log files.",
    )
    parser.add_argument("logfiles", nargs="+", help="paths to log files to merge")
    args = parser.parse_args(argv)
    return run_interactive(args.logfiles)


if __name__ == "__main__":
    raise SystemExit(main())
