"""Minimal command-line entry point for the log parser and braid renderer.

Takes one or more log file paths, parses each with its mixed timestamp
formats, merges the results into one chronological, source-tagged event
list, and prints it either as plain lines or, with ``--braid``, as the
colored-thread rendering (shown here without actual terminal color, since
painting a curses screen is a later milestone).

``--only``/``--exclude`` filter that merged timeline down to a subset of
sources (the non-interactive equivalent of toggling sources on and off in
the curses browser, see ``TimelineController``), and ``--export`` writes
the resulting timeline back out as one plain unified log file instead of
printing it, via ``exporter.export_to_file``.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from typing import Sequence

from .braid import braid
from .exporter import export_to_file
from .parser import Event, parse_files
from .tui import run_interactive


def _filter_events(
    events: list[Event], *, only: str | None, exclude: str | None
) -> list[Event]:
    if only:
        wanted = {name.strip() for name in only.split(",") if name.strip()}
        return [event for event in events if event.source in wanted]
    if exclude:
        unwanted = {name.strip() for name in exclude.split(",") if name.strip()}
        return [event for event in events if event.source not in unwanted]
    return events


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
        "time window, number keys toggle sources on/off, e exports the "
        "currently active sources to a plain log file, q quits",
    )
    parser.add_argument(
        "--follow",
        action="store_true",
        help="with --interactive, keep watching the given files for newly "
        "appended lines and extend the braid live as they arrive",
    )
    filter_group = parser.add_mutually_exclusive_group()
    filter_group.add_argument(
        "--only",
        metavar="SOURCES",
        help="comma-separated list of source names to keep; all others are dropped",
    )
    filter_group.add_argument(
        "--exclude",
        metavar="SOURCES",
        help="comma-separated list of source names to drop",
    )
    parser.add_argument(
        "--export",
        metavar="PATH",
        help="write the (optionally filtered) merged timeline to PATH as one "
        "plain unified log file instead of printing it",
    )
    args = parser.parse_args(argv)

    if args.follow and not args.interactive:
        parser.error("--follow requires --interactive")

    if args.interactive:
        return run_interactive(args.logfiles, follow=args.follow)

    events = parse_files(args.logfiles)
    events = _filter_events(events, only=args.only, exclude=args.exclude)

    if args.export:
        count = export_to_file(events, args.export)
        print(f"wrote {count} events to {args.export}")
        return 0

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
