# logbraid

A terminal TUI that ingests several timestamped log files and transforms
them into one unified timeline, rendered as braided colored threads, so you
can toggle sources and scrub the time window instead of eyeballing five
scrolling terminals at once.

An earlier milestone built the log parser: it reads any number of log
files, each possibly using a different timestamp format, and merges them
into one sorted, source-tagged list of events. A second milestone added
the braid renderer: it turns that event list into rows of colored
"threads", one per source, that cross over each other as different
sources take turns being the most recently active -- the visual braid
the project is named after. Rendering is a pure function from events to
plain data (characters plus abstract color ids), independent of any
terminal, so it can be golden-tested.

A third milestone added the interactive curses browser: arrow keys
scroll the visible time window up and down the braided timeline, and
number keys toggle individual sources on and off so you can isolate
just the threads you care about. The key-press state machine (which
sources are active, which rows are scrolled into view) lives in a
plain Python class with no curses calls in it, so it is unit-tested
directly; only the actual screen-painting loop needs a real terminal
to run.

A fourth milestone added the exporter: whatever subset of sources you've
currently filtered down to, merged and sorted, can be flattened back
out into one plain unified log file that any other tool can read. In
the curses browser this is bound to the `e` key; from the command line
`--only`/`--exclude` apply the same source filtering without a
terminal, and `--export` writes the result to a file.

This milestone adds live tail mode: with `--interactive --follow`, the
browser keeps watching the given files after the initial parse and
extends the braid as new lines are appended, the same thing `tail -f`
shows you but turned into new rows instead of raw text. The view stays
pinned to the newest row as events arrive; scrolling back to read
history pauses that pinning so you aren't yanked forward mid-read, and
`f` (or End) jumps back to the end and resumes it. A line still being
written (no trailing newline yet) is left for the next check rather
than read half-finished, and a continuation line such as a stack trace
folds into its parent event even if it arrives on a later check. This
file-watching logic lives in its own module with no curses calls in
it, so it is unit-tested directly against real temporary files.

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
from logbraid import parse_files, braid, export_to_file

events = parse_files(["service-a.log", "service-b.log"])
for event in events:
    print(event.timestamp.isoformat(), event.source, event.message)

# Render the same events as braided colored threads, 80 columns wide.
for row in braid(events, width=80):
    print(row.plain_text)          # the row as plain text
    for segment in row.segments:   # or walk its colored pieces yourself
        ...  # segment.text, segment.color (an abstract palette id)

# Flatten a (possibly filtered) event list back into one plain log file.
export_to_file(events, "unified.log")

# Follow the same files for newly appended lines after the initial parse.
from logbraid import MultiTailer

tailer = MultiTailer(["service-a.log", "service-b.log"], start_at_end=True)
for tailed in tailer.poll():          # call again later, e.g. on a timer
    tailed.event                      # the new (or amended) Event
    tailed.is_amendment               # True for a continuation line that
                                       # should replace the previous row
                                       # for its source instead of adding one
```

Or from the command line, to merge and print several log files in
chronological order:

```sh
python3 -m logbraid.cli service-a.log service-b.log
```

Add `--braid` to render the same timeline as braided threads instead
(`--width` controls the line width; it defaults to the current terminal
width):

```sh
python3 -m logbraid.cli service-a.log service-b.log --braid
```

Add `--interactive` instead to open the braid in a full-screen curses
browser:

```sh
python3 -m logbraid.cli service-a.log service-b.log --interactive
```

Inside the browser:

- Up / Down / Left / Right arrows scroll the visible time window one
  row at a time; Page Up / Page Down scroll a full screen at a time;
  Home jumps back to the start of the timeline.
- Number keys `1`-`9` (and `0` for a tenth source) toggle that source's
  thread on or off. The status line at the bottom lists each source's
  number and whether it is currently active.
- `e` exports the currently active sources, merged and sorted, to
  `logbraid-export.log` in the current directory, as one plain log file.
- `f` or End jumps to the newest row.
- `q` quits.

Add `--follow` to keep watching the files for newly appended lines
after the initial parse, extending the braid live instead of showing a
fixed snapshot:

```sh
python3 -m logbraid.cli service-a.log service-b.log --interactive --follow
```

While following, the view stays pinned to the newest row as new lines
arrive; scrolling back with the arrow keys pauses that so you can read
history undisturbed, and the status line shows `[tail: paused (f to
resume)]` until you press `f` (or End) to jump back to the end.

To filter and export from the command line without the interactive
browser, use `--only` or `--exclude` with `--export`:

```sh
# Keep just service-a's events and write them to one plain log file.
python3 -m logbraid.cli service-a.log service-b.log --only service-a.log --export unified.log

# Or drop a noisy source instead of naming the ones to keep.
python3 -m logbraid.cli service-a.log service-b.log --exclude service-b.log --export unified.log
```

`--export` writes the merged (and, if given, filtered) timeline as one
event per line, each in a normalized ISO 8601 timestamp regardless of
the format it was originally written in, instead of printing it to the
terminal.

Run the test suite with:

```sh
python3 -m unittest discover -s tests
```

## Status

This project is built autonomously, one milestone at a time, and each
change is gated on its automated tests passing. No functionality is
considered part of the project until its tests are green.
