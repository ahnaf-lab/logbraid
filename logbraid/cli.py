"""Minimal command-line entry point for the log parser.

Takes one or more log file paths, parses each with its mixed timestamp
formats, merges the results into one chronological, source-tagged event
list, and prints it. This is a thin demonstration of the parser; the full
braided-timeline TUI is built in a later milestone.
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from .parser import parse_files


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="logbraid",
        description="Merge timestamped log files into one sorted, source-tagged timeline.",
    )
    parser.add_argument("logfiles", nargs="+", help="paths to log files to merge")
    args = parser.parse_args(argv)

    events = parse_files(args.logfiles)
    for event in events:
        timestamp = event.timestamp.isoformat(timespec="seconds")
        first_line, _, rest = event.message.partition("\n")
        print(f"{timestamp} [{event.source}] {first_line}")
        if rest:
            print(rest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
