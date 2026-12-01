"""Minimal command-line entry point for the log parser and braid renderer.

Takes one or more log file paths, parses each with its mixed timestamp
formats, merges the results into one chronological, source-tagged event
list, and prints it either as plain lines or, with ``--braid``, as the
colored-thread rendering (shown here without actual terminal color, since
painting a curses screen is a later milestone).
"""

from __future__ import annotations

import argparse
import shutil
import sys
from typing import Sequence

from .braid import braid
from .parser import parse_files
from .tui import run_interactive


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="logbraid",
        description="Merge timestamped log files into one sorted, source-tagged timeline.",
    )
    parser.add_argument("logfiles", nargs="+", help="paths to log files to merge")
    parser.add_argument(
        "--braid",
        action="store_true",
        help="render the timeline as braided colored threads instead of plain lines",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=None,
        help="line width to render the braid at (default: current terminal width)",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="launch an interactive curses browser: arrow keys scroll the "
        "time window, number keys toggle sources on/off, q quits",
    )
    args = parser.parse_args(argv)

    if args.interactive:
        return run_interactive(args.logfiles)

    events = parse_files(args.logfiles)

    if args.braid:
        width = args.width if args.width is not None else shutil.get_terminal_size().columns
        for row in braid(events, width):
            print(row.plain_text)
        return 0

    for event in events:
        timestamp = event.timestamp.isoformat(timespec="seconds")
        first_line, _, rest = event.message.partition("\n")
        print(f"{timestamp} [{event.source}] {first_line}")
        if rest:
            print(rest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
