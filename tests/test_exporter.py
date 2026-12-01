import tempfile
import unittest
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

from logbraid.controller import TimelineController
from logbraid.exporter import export_events, export_to_file, format_event
from logbraid.parser import Event


def _event(second: int, source: str, message: str = "ok") -> Event:
    return Event(
        timestamp=datetime(2024, 1, 1, 0, 0, second, tzinfo=timezone.utc),
        source=source,
        message=message,
        line_no=second + 1,
    )


class FormatEventTests(unittest.TestCase):
    def test_formats_timestamp_source_and_message_on_one_line(self):
        event = _event(5, "app", "started up")
        line = format_event(event)
        self.assertEqual(line, "2024-01-01T00:00:05.000+00:00 [app] started up")

    def test_multiline_message_indents_continuation_lines(self):
        event = _event(1, "app", "boom\ntraceback line 1\ntraceback line 2")
        line = format_event(event)
        expected = (
            "2024-01-01T00:00:01.000+00:00 [app] boom\n"
            "    traceback line 1\n"
            "    traceback line 2"
        )
        self.assertEqual(line, expected)


class ExportEventsTests(unittest.TestCase):
    def test_writes_one_line_per_event_in_given_order(self):
        events = [_event(2, "b"), _event(1, "a")]
        stream = StringIO()
        count = export_events(events, stream)
        self.assertEqual(count, 2)
        lines = stream.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("[b]", lines[0])
        self.assertIn("[a]", lines[1])

    def test_empty_event_list_writes_nothing(self):
        stream = StringIO()
        count = export_events([], stream)
        self.assertEqual(count, 0)
        self.assertEqual(stream.getvalue(), "")


class ExportToFileTests(unittest.TestCase):
    def test_writes_events_to_disk_and_returns_count(self):
        events = [_event(1, "a"), _event(2, "b"), _event(3, "c")]
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "unified.log"
            count = export_to_file(events, destination)
            self.assertEqual(count, 3)
            contents = destination.read_text(encoding="utf-8")
            self.assertEqual(len(contents.splitlines()), 3)
            self.assertIn("[a]", contents)
            self.assertIn("[c]", contents)

    def test_overwrites_an_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "unified.log"
            destination.write_text("stale content that must not survive\n")
            export_to_file([_event(1, "a")], destination)
            contents = destination.read_text(encoding="utf-8")
            self.assertNotIn("stale content", contents)


class ControllerExportTests(unittest.TestCase):
    def test_export_only_includes_active_sources(self):
        events = [_event(1, "a"), _event(2, "b"), _event(3, "c")]
        controller = TimelineController(events)
        controller.toggle_source(1)  # deactivate "a"

        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "filtered.log"
            count = controller.export(destination)
            self.assertEqual(count, 2)
            contents = destination.read_text(encoding="utf-8")
            self.assertNotIn("[a]", contents)
            self.assertIn("[b]", contents)
            self.assertIn("[c]", contents)

    def test_export_preserves_the_order_events_were_given_in(self):
        # Mirrors real usage where parse_files already hands the controller
        # a chronologically sorted list; export must not reorder it.
        events = [_event(1, "b"), _event(2, "a"), _event(3, "a")]
        controller = TimelineController(events)

        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "ordered.log"
            controller.export(destination)
            lines = destination.read_text(encoding="utf-8").splitlines()
            seconds = [line.split("T00:00:")[1][:2] for line in lines]
            self.assertEqual(seconds, ["01", "02", "03"])


if __name__ == "__main__":
    unittest.main()
