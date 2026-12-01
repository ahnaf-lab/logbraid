"""Write a sequence of events back out as one plain, unified log file.

This is the inverse of the parser: where ``parser.parse_files`` reads many
source-tagged files, each in its own timestamp format, into one sorted
event list, ``export_events`` writes such a list back out as plain text,
one line per event, in a single normalized ISO 8601 timestamp format
regardless of what format each event originally came from. Continuation
lines of a multi-line message are indented so they stay visually
distinguishable from the start of the next event.

This is what lets a user filter a timeline down to just the sources they
care about (via ``TimelineController.active_sources`` in the interactive
browser, or ``--only``/``--exclude`` on the command line) and then flatten
the result into one ordinary log file that any other tool can read.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence, TextIO

from .parser import Event

__all__ = ["format_event", "export_events", "export_to_file"]


def format_event(event: Event) -> str:
    """Render one ``Event`` as a single plain-text log line.

    The line is ``<iso-8601 timestamp> [<source>] <first line of message>``.
    Any remaining lines of a multi-line message follow on their own
    indented lines so they read as a continuation rather than a new event.
    """
    timestamp = event.timestamp.isoformat(timespec="milliseconds")
    first_line, _, rest = event.message.partition("\n")
    line = f"{timestamp} [{event.source}] {first_line}"
    if rest:
        indented = "\n".join(f"    {part}" for part in rest.splitlines())
        line = f"{line}\n{indented}"
    return line


def export_events(events: Sequence[Event], stream: TextIO) -> int:
    """Write ``events`` to ``stream`` as a plain unified log, in the order
    given (callers that want chronological output should pass
    already-sorted events, e.g. from ``parse_files``).

    Returns the number of events written.
    """
    count = 0
    for event in events:
        stream.write(format_event(event))
        stream.write("\n")
        count += 1
    return count


def export_to_file(events: Sequence[Event], path: Path | str) -> int:
    """Convenience wrapper around ``export_events`` that opens ``path``
    for writing and writes ``events`` to it as a plain unified log.

    Returns the number of events written. The destination's parent
    directory must already exist; this function only creates the file
    itself.
    """
    destination = Path(path)
    with destination.open("w", encoding="utf-8") as handle:
        return export_events(events, handle)
