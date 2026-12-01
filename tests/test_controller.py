import curses
import unittest
from datetime import datetime, timedelta, timezone

from logbraid.controller import TimelineController
from logbraid.parser import Event
from logbraid.tail import TailedEvent


def _event(second: int, source: str) -> Event:
    return Event(
        timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=second),
        source=source,
        message=f"{source} message {second}",
        line_no=second + 1,
    )


def _events():
    # Thirty events round-robining across three sources, so there's more
    # than one window's worth of rows to scroll through.
    sources = ["a", "b", "c"]
    return [_event(i, sources[i % 3]) for i in range(30)]


class InitialStateTests(unittest.TestCase):
    def test_all_sources_start_active(self):
        controller = TimelineController(_events())
        self.assertEqual(controller.sources, ["a", "b", "c"])
        self.assertEqual(controller.active_sources, {"a", "b", "c"})

    def test_scroll_offset_starts_at_zero(self):
        controller = TimelineController(_events())
        self.assertEqual(controller.scroll_offset, 0)


class ToggleSourceTests(unittest.TestCase):
    def test_toggle_removes_source_from_rendered_rows(self):
        controller = TimelineController(_events())
        controller.toggle_source(1)  # "a"
        self.assertNotIn("a", controller.active_sources)
        rows = controller.rows(width=40)
        self.assertTrue(all(row.event.source != "a" for row in rows))

    def test_toggle_twice_reactivates_source(self):
        controller = TimelineController(_events())
        controller.toggle_source(2)  # "b"
        controller.toggle_source(2)
        self.assertIn("b", controller.active_sources)

    def test_cannot_deactivate_the_last_active_source(self):
        controller = TimelineController(_events())
        controller.toggle_source(1)
        controller.toggle_source(2)
        controller.toggle_source(3)
        # "c" is still the sole active source; toggling it again must be a
        # no-op so the view is never left completely empty.
        self.assertEqual(controller.active_sources, {"c"})

    def test_out_of_range_number_is_ignored(self):
        controller = TimelineController(_events())
        before = set(controller.active_sources)
        controller.toggle_source(9)
        controller.toggle_source(0)
        self.assertEqual(controller.active_sources, before)


class ScrollTests(unittest.TestCase):
    def test_scroll_cannot_go_negative(self):
        controller = TimelineController(_events(), window_size=5)
        controller.scroll(-100)
        self.assertEqual(controller.scroll_offset, 0)

    def test_scroll_is_clamped_to_last_full_window(self):
        controller = TimelineController(_events(), window_size=5)
        total_rows = len(controller.rows(width=40))
        controller.scroll(1000)
        controller.visible_rows(width=40)
        self.assertEqual(controller.scroll_offset, total_rows - 5)

    def test_visible_rows_returns_at_most_window_size_rows(self):
        controller = TimelineController(_events(), window_size=7)
        rows = controller.visible_rows(width=40)
        self.assertEqual(len(rows), 7)

    def test_scrolling_forward_advances_the_window(self):
        controller = TimelineController(_events(), window_size=5)
        first_window = controller.visible_rows(width=40)
        controller.scroll(5)
        second_window = controller.visible_rows(width=40)
        self.assertNotEqual(
            [row.event.line_no for row in first_window],
            [row.event.line_no for row in second_window],
        )

    def test_scroll_to_start_resets_offset(self):
        controller = TimelineController(_events(), window_size=5)
        controller.scroll(10)
        controller.scroll_to_start()
        self.assertEqual(controller.scroll_offset, 0)


class HandleKeyTests(unittest.TestCase):
    def test_q_requests_quit(self):
        controller = TimelineController(_events())
        self.assertFalse(controller.handle_key(ord("q")))

    def test_other_keys_do_not_request_quit(self):
        controller = TimelineController(_events())
        self.assertTrue(controller.handle_key(curses.KEY_DOWN))

    def test_down_arrow_scrolls_forward(self):
        controller = TimelineController(_events(), window_size=5)
        controller.handle_key(curses.KEY_DOWN)
        self.assertEqual(controller.scroll_offset, 1)

    def test_up_arrow_does_not_go_below_zero(self):
        controller = TimelineController(_events(), window_size=5)
        controller.handle_key(curses.KEY_UP)
        self.assertEqual(controller.scroll_offset, 0)

    def test_page_down_scrolls_by_a_full_window(self):
        controller = TimelineController(_events(), window_size=5)
        controller.handle_key(curses.KEY_NPAGE)
        self.assertEqual(controller.scroll_offset, 5)

    def test_digit_key_toggles_matching_source(self):
        controller = TimelineController(_events())
        controller.handle_key(ord("2"))  # "b" is the 2nd sorted source
        self.assertNotIn("b", controller.active_sources)


class IngestTests(unittest.TestCase):
    def test_new_event_is_appended_as_a_row(self):
        controller = TimelineController(_events(), window_size=5)
        before = len(controller.rows(width=40))
        new_event = _event(100, "a")
        controller.ingest([TailedEvent(new_event, is_amendment=False)])
        after = controller.rows(width=40)
        self.assertEqual(len(after), before + 1)
        self.assertIs(after[-1].event, new_event)

    def test_amendment_replaces_the_last_event_for_its_source_in_place(self):
        controller = TimelineController(_events(), window_size=5)
        before = len(controller.rows(width=40))
        base = _event(100, "a")
        controller.ingest([TailedEvent(base, is_amendment=False)])
        amended = Event(
            timestamp=base.timestamp,
            source=base.source,
            message=base.message + "\nmore detail",
            line_no=base.line_no,
        )
        controller.ingest([TailedEvent(amended, is_amendment=True)])
        rows = controller.rows(width=40)
        # The amendment updates the existing row rather than adding one.
        self.assertEqual(len(rows), before + 1)
        self.assertIn("more detail", rows[-1].event.message)

    def test_ingest_from_an_unknown_source_adds_it_to_sources(self):
        controller = TimelineController(_events())
        self.assertNotIn("d", controller.sources)
        controller.ingest([TailedEvent(_event(100, "d"), is_amendment=False)])
        self.assertIn("d", controller.sources)
        self.assertIn("d", controller.active_sources)

    def test_ingest_returns_count_of_appended_rows_not_amendments(self):
        controller = TimelineController(_events())
        base = _event(100, "a")
        appended = controller.ingest(
            [
                TailedEvent(base, is_amendment=False),
                TailedEvent(
                    Event(base.timestamp, base.source, base.message + "\nmore", base.line_no),
                    is_amendment=True,
                ),
            ]
        )
        self.assertEqual(appended, 1)


class FollowTailTests(unittest.TestCase):
    def test_follow_tail_defaults_to_off(self):
        controller = TimelineController(_events())
        self.assertFalse(controller.follow_tail)

    def test_follow_tail_pins_view_to_the_newest_row(self):
        controller = TimelineController(_events(), window_size=5)
        controller.follow_tail = True
        controller.ingest([TailedEvent(_event(100, "a"), is_amendment=False)])
        rows = controller.visible_rows(width=40)
        self.assertIs(rows[-1].event, controller.events[-1])

    def test_scrolling_backward_turns_off_follow_tail(self):
        controller = TimelineController(_events(), window_size=5)
        controller.follow_tail = True
        controller.scroll(-1)
        self.assertFalse(controller.follow_tail)

    def test_scroll_to_end_turns_follow_tail_back_on(self):
        controller = TimelineController(_events(), window_size=5)
        controller.scroll(-1)
        self.assertFalse(controller.follow_tail)
        controller.scroll_to_end()
        self.assertTrue(controller.follow_tail)

    def test_end_key_resumes_follow(self):
        controller = TimelineController(_events(), window_size=5)
        controller.handle_key(curses.KEY_END)
        self.assertTrue(controller.follow_tail)


if __name__ == "__main__":
    unittest.main()
