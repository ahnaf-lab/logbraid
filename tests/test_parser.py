import tempfile
import unittest
from datetime import timezone
from pathlib import Path

from logbraid.parser import Event, parse_file, parse_files, parse_line


class ParseLineTests(unittest.TestCase):
    def test_parses_iso_with_milliseconds_and_zulu(self):
        event = parse_line(
            "2024-01-31T13:45:02.123Z something broke\n",
            line_no=1,
            source="app",
        )
        self.assertIsNotNone(event)
        self.assertEqual(event.timestamp.year, 2024)
        self.assertEqual(event.timestamp.month, 1)
        self.assertEqual(event.timestamp.day, 31)
        self.assertEqual(event.timestamp.hour, 13)
        self.assertEqual(event.timestamp.microsecond, 123000)
        self.assertEqual(event.timestamp.tzinfo, timezone.utc)
        self.assertEqual(event.message, "something broke")
        self.assertEqual(event.source, "app")

    def test_parses_python_logging_style_comma_millis(self):
        event = parse_line(
            "2024-02-01 09:00:00,500 WARN disk almost full",
            line_no=5,
            source="worker",
        )
        self.assertIsNotNone(event)
        self.assertEqual(event.timestamp.microsecond, 500000)
        self.assertEqual(event.message, "WARN disk almost full")

    def test_parses_syslog_style_with_reference_year(self):
        event = parse_line(
            "Jan 31 13:45:02 host sshd[123]: accepted password",
            line_no=1,
            source="auth.log",
            reference_year=2023,
        )
        self.assertIsNotNone(event)
        self.assertEqual(event.timestamp.year, 2023)
        self.assertEqual(event.timestamp.month, 1)
        self.assertEqual(event.timestamp.day, 31)

    def test_parses_apache_style_with_timezone_offset(self):
        event = parse_line(
            "[31/Jan/2024:13:45:02 -0700] GET /index.html 200",
            line_no=1,
            source="access.log",
        )
        self.assertIsNotNone(event)
        # 13:45:02 -0700 is 20:45:02 UTC
        self.assertEqual(event.timestamp.hour, 20)
        self.assertEqual(event.timestamp.tzinfo, timezone.utc)

    def test_parses_unix_epoch_seconds(self):
        event = parse_line(
            "1706708702 service started",
            line_no=1,
            source="boot.log",
        )
        self.assertIsNotNone(event)
        self.assertEqual(event.timestamp.timestamp(), 1706708702)

    def test_returns_none_for_unrecognized_timestamp(self):
        event = parse_line("not a timestamp at all", line_no=1, source="x")
        self.assertIsNone(event)

    def test_mixed_formats_normalize_to_comparable_utc(self):
        iso_event = parse_line(
            "2024-01-31T20:45:02Z iso", line_no=1, source="a"
        )
        apache_event = parse_line(
            "[31/Jan/2024:13:45:02 -0700] apache", line_no=1, source="b"
        )
        self.assertEqual(iso_event.timestamp, apache_event.timestamp)


class ParseFileTests(unittest.TestCase):
    def test_continuation_lines_attach_to_previous_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text(
                "2024-01-01T00:00:00Z first event\n"
                "    at module.function(line 12)\n"
                "    at module.caller(line 4)\n"
                "2024-01-01T00:00:05Z second event\n"
            )
            events = parse_file(path)
            self.assertEqual(len(events), 2)
            self.assertIn("first event", events[0].message)
            self.assertIn("at module.function", events[0].message)
            self.assertIn("at module.caller", events[0].message)
            self.assertEqual(events[1].message, "second event")

    def test_leading_unparseable_lines_are_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text(
                "garbage header with no timestamp\n"
                "2024-01-01T00:00:00Z real event\n"
            )
            events = parse_file(path)
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0].message, "real event")

    def test_source_defaults_to_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "service-a.log"
            path.write_text("2024-01-01T00:00:00Z hello\n")
            events = parse_file(path)
            self.assertEqual(events[0].source, "service-a.log")

    def test_explicit_source_overrides_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "service-a.log"
            path.write_text("2024-01-01T00:00:00Z hello\n")
            events = parse_file(path, source="custom-tag")
            self.assertEqual(events[0].source, "custom-tag")


class ParseFilesTests(unittest.TestCase):
    def test_merges_and_sorts_events_from_multiple_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            file_a = tmp_path / "a.log"
            file_b = tmp_path / "b.log"
            file_a.write_text(
                "2024-01-01T00:00:00Z a-first\n"
                "2024-01-01T00:00:10Z a-second\n"
            )
            file_b.write_text("2024-01-01T00:00:05Z b-only\n")

            events = parse_files([file_a, file_b])

            self.assertEqual(len(events), 3)
            self.assertEqual(
                [event.message for event in events],
                ["a-first", "b-only", "a-second"],
            )
            self.assertEqual(
                [event.source for event in events],
                ["a.log", "b.log", "a.log"],
            )
            timestamps = [event.timestamp for event in events]
            self.assertEqual(timestamps, sorted(timestamps))

    def test_returns_event_dataclass_instances(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.log"
            path.write_text("2024-01-01T00:00:00Z only\n")
            events = parse_files([path])
            self.assertIsInstance(events[0], Event)


if __name__ == "__main__":
    unittest.main()
