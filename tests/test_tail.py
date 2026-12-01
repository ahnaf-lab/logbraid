import tempfile
import unittest
from pathlib import Path

from logbraid.tail import FileTailer, MultiTailer


class FileTailerTests(unittest.TestCase):
    def test_poll_returns_nothing_once_caught_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text("2024-01-01T00:00:00Z first\n")
            tailer = FileTailer(path)
            first = tailer.poll()
            self.assertEqual(len(first), 1)
            self.assertEqual(tailer.poll(), [])  # unchanged since the last poll

    def test_poll_returns_lines_appended_after_construction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text("2024-01-01T00:00:00Z first\n")
            tailer = FileTailer(path)
            tailer.poll()  # consume the initial content
            with path.open("a") as handle:
                handle.write("2024-01-01T00:00:05Z second\n")
            tailed = tailer.poll()
            self.assertEqual(len(tailed), 1)
            self.assertFalse(tailed[0].is_amendment)
            self.assertEqual(tailed[0].event.message, "second")

    def test_incomplete_trailing_line_is_held_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text("")
            tailer = FileTailer(path)
            with path.open("a") as handle:
                handle.write("2024-01-01T00:00:00Z no newline yet")
            self.assertEqual(tailer.poll(), [])
            with path.open("a") as handle:
                handle.write("\n")
            tailed = tailer.poll()
            self.assertEqual(len(tailed), 1)
            self.assertEqual(tailed[0].event.message, "no newline yet")

    def test_continuation_line_amends_the_previous_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text("")
            tailer = FileTailer(path)
            with path.open("a") as handle:
                handle.write("2024-01-01T00:00:00Z boom\n")
                handle.write("    at some.trace(line 1)\n")
            tailed = tailer.poll()
            self.assertEqual(len(tailed), 2)
            self.assertFalse(tailed[0].is_amendment)
            self.assertTrue(tailed[1].is_amendment)
            self.assertIn("at some.trace", tailed[1].event.message)
            self.assertIn("boom", tailed[1].event.message)

    def test_continuation_line_amends_across_separate_polls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text("")
            tailer = FileTailer(path)
            with path.open("a") as handle:
                handle.write("2024-01-01T00:00:00Z boom\n")
            first = tailer.poll()
            with path.open("a") as handle:
                handle.write("    continuation line\n")
            second = tailer.poll()
            self.assertEqual(len(first), 1)
            self.assertEqual(len(second), 1)
            self.assertTrue(second[0].is_amendment)
            self.assertIn("continuation line", second[0].event.message)

    def test_start_at_end_skips_existing_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text("2024-01-01T00:00:00Z already here\n")
            tailer = FileTailer(path, start_at_end=True)
            self.assertEqual(tailer.poll(), [])
            with path.open("a") as handle:
                handle.write("2024-01-01T00:00:05Z newly arrived\n")
            tailed = tailer.poll()
            self.assertEqual(len(tailed), 1)
            self.assertEqual(tailed[0].event.message, "newly arrived")

    def test_truncated_file_restarts_tailing_from_the_beginning(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text("2024-01-01T00:00:00Z one\n2024-01-01T00:00:01Z two\n")
            tailer = FileTailer(path)
            tailer.poll()
            path.write_text("2024-01-01T00:00:02Z rotated\n")
            tailed = tailer.poll()
            self.assertEqual(len(tailed), 1)
            self.assertEqual(tailed[0].event.message, "rotated")

    def test_missing_file_returns_no_events(self):
        tailer = FileTailer("/nonexistent/path/does-not-exist.log")
        self.assertEqual(tailer.poll(), [])

    def test_source_defaults_to_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "service-a.log"
            path.write_text("")
            tailer = FileTailer(path)
            self.assertEqual(tailer.source, "service-a.log")


class MultiTailerTests(unittest.TestCase):
    def test_poll_merges_sorted_by_timestamp_across_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            file_a = tmp_path / "a.log"
            file_b = tmp_path / "b.log"
            file_a.write_text("")
            file_b.write_text("")
            tailer = MultiTailer([file_a, file_b])
            with file_a.open("a") as handle:
                handle.write("2024-01-01T00:00:10Z a-event\n")
            with file_b.open("a") as handle:
                handle.write("2024-01-01T00:00:05Z b-event\n")
            tailed = tailer.poll()
            self.assertEqual([t.event.message for t in tailed], ["b-event", "a-event"])

    def test_sources_lists_each_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            file_a = tmp_path / "a.log"
            file_b = tmp_path / "b.log"
            file_a.write_text("")
            file_b.write_text("")
            tailer = MultiTailer([file_a, file_b])
            self.assertEqual(tailer.sources, ["a.log", "b.log"])


if __name__ == "__main__":
    unittest.main()
