import unittest
from datetime import datetime, timezone

from logbraid.braid import Segment, assign_colors, braid
from logbraid.parser import Event


def _event(second: int, source: str, message: str) -> Event:
    return Event(
        timestamp=datetime(2024, 1, 1, 0, 0, second, tzinfo=timezone.utc),
        source=source,
        message=message,
        line_no=1,
    )


class AssignColorsTests(unittest.TestCase):
    def test_colors_are_assigned_by_sorted_order_not_input_order(self):
        self.assertEqual(
            assign_colors(["c", "a", "b"]),
            {"a": 1, "b": 2, "c": 3},
        )

    def test_duplicate_sources_do_not_consume_extra_colors(self):
        colors = assign_colors(["x", "x", "y"])
        self.assertEqual(colors, {"x": 1, "y": 2})

    def test_colors_wrap_around_the_palette_past_eight_sources(self):
        sources = [f"s{i}" for i in range(10)]
        colors = assign_colors(sources)
        self.assertEqual(colors["s0"], colors["s8"])
        self.assertEqual(colors["s1"], colors["s9"])
        self.assertEqual(len(set(colors.values())), 8)


class BraidGoldenTests(unittest.TestCase):
    """Pin the exact rendered output for a fixed sequence of events.

    These are golden tests: the expected strings below were produced by
    the renderer itself and checked by hand against the swap rule
    described in braid.py's docstring, then pinned so any future change
    to the rendering has to be a deliberate, reviewed change.
    """

    def setUp(self):
        self.events = [
            _event(0, "a", "alpha one"),
            _event(1, "b", "bravo one"),
            _event(2, "c", "charlie one"),
            _event(3, "c", "charlie two"),
            _event(4, "a", "alpha two"),
        ]

    def test_golden_plain_text_sequence(self):
        rows = braid(self.events, width=40)
        self.assertEqual(
            [row.plain_text for row in rows],
            [
                "* | |  [a] alpha one",
                "* / |  [b] bravo one",
                "| * /  [c] charlie one",
                "* / |  [c] charlie two",
                "| * /  [a] alpha two",
            ],
        )

    def test_golden_segments_for_first_crossing_row(self):
        rows = braid(self.events, width=40)
        # Row for "bravo one": b was in the middle lane and crosses left
        # past a, which was left-most -- a cross-left/cross-right pair.
        self.assertEqual(
            rows[1].segments,
            (
                Segment("*", 2),
                Segment(" ", 0),
                Segment("/", 1),
                Segment(" ", 0),
                Segment("|", 3),
                Segment(" ", 0),
                Segment(" ", 0),
                Segment("[b] bravo one", 2),
            ),
        )

    def test_lane_order_drifts_left_for_repeatedly_active_source(self):
        # c starts right-most (lane 2) but is active twice in a row, so its
        # second event's node ends up one lane left of its first.
        rows = braid(self.events, width=40)
        charlie_rows = [row for row in rows if row.event.source == "c"]
        first_node_index = charlie_rows[0].plain_text.index("*")
        second_node_index = charlie_rows[1].plain_text.index("*")
        self.assertLess(second_node_index, first_node_index)

    def test_row_never_exceeds_requested_width(self):
        rows = braid(self.events, width=15)
        for row in rows:
            self.assertLessEqual(len(row.plain_text), 15)

    def test_long_message_is_truncated_with_ellipsis(self):
        events = [_event(0, "alpha", "a very long message that needs truncating")]
        rows = braid(events, width=15)
        self.assertEqual(rows[0].plain_text, "*  [alpha] a v…")
        self.assertEqual(len(rows[0].plain_text), 15)

    def test_width_smaller_than_thread_still_bounded(self):
        events = [_event(0, "alpha", "hello")]
        rows = braid(events, width=2)
        self.assertEqual(rows[0].plain_text, "* ")

    def test_zero_width_yields_empty_row(self):
        events = [_event(0, "alpha", "hello")]
        rows = braid(events, width=0)
        self.assertEqual(rows[0].plain_text, "")
        self.assertEqual(rows[0].segments, ())

    def test_no_events_yields_no_rows(self):
        self.assertEqual(braid([], width=40), [])

    def test_single_source_has_no_crossing_characters(self):
        events = [
            _event(0, "solo", "first"),
            _event(1, "solo", "second"),
            _event(2, "solo", "third"),
        ]
        rows = braid(events, width=40)
        for row in rows:
            self.assertNotIn("/", row.plain_text)
            self.assertNotIn("\\", row.plain_text)
            self.assertTrue(row.plain_text.startswith("* "))

    def test_each_row_preserves_its_source_event(self):
        rows = braid(self.events, width=40)
        self.assertEqual([row.event.source for row in rows], ["a", "b", "c", "c", "a"])


if __name__ == "__main__":
    unittest.main()
