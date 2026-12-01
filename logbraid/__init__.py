"""logbraid: merge timestamped log files into one unified, sorted timeline."""

from .braid import BraidRow, Segment, assign_colors, braid
from .controller import TimelineController
from .exporter import export_events, export_to_file, format_event
from .parser import Event, parse_file, parse_files, parse_line
from .tail import FileTailer, MultiTailer, TailedEvent

__all__ = [
    "Event",
    "parse_file",
    "parse_files",
    "parse_line",
    "BraidRow",
    "Segment",
    "assign_colors",
    "braid",
    "TimelineController",
    "format_event",
    "export_events",
    "export_to_file",
    "FileTailer",
    "MultiTailer",
    "TailedEvent",
]
