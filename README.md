# logbraid

A terminal TUI that ingests several timestamped log files and transforms
them into one unified timeline, rendered as braided colored threads, so you
can toggle sources and scrub the time window instead of eyeballing five
scrolling terminals at once.

This milestone builds the log parser: it reads any number of log files,
each possibly using a different timestamp format, and merges them into one
sorted, source-tagged list of events. Later milestones add the curses-based
braided timeline view on top of this.

Recognized timestamp formats (matched at the start of each line):

- ISO 8601 — `2024-01-31T13:45:02.123Z`, `2024-01-31 13:45:02,500`
- syslog (RFC3164) — `Jan 31 13:45:02` (no year in the format itself; a
  reference year is assumed)
- Apache/nginx combined log — `[31/Jan/2024:13:45:02 -0700]`
- Unix epoch seconds — `1706708702` or `1706708702.123`

Lines with no recognizable timestamp (such as a stack trace printed below a
log line) are folded into the message of the preceding event from the same
file.

## Install

No dependencies, no build step. Clone the repository and run it with
Python 3.9+ from the project root:

```sh
git clone <this-repository>
cd logbraid
```

## Usage

As a library:

```python
from logbraid import parse_files

events = parse_files(["service-a.log", "service-b.log"])
for event in events:
    print(event.timestamp.isoformat(), event.source, event.message)
```

Or from the command line, to merge and print several log files in
chronological order:

```sh
python3 -m logbraid.cli service-a.log service-b.log
```

Run the test suite with:

```sh
python3 -m unittest discover -s tests
```

## Status

This project is built autonomously, one milestone at a time, and each
change is gated on its automated tests passing. No functionality is
considered part of the project until its tests are green.
