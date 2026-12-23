"""Mouse clicks collected by the host between frames.

Polling the button state once per frame can miss a quick click or a double click, so the host records
every completed click here and the interactive scene takes them once per frame.
"""
from __future__ import annotations

from dataclasses import dataclass

DOUBLE_CLICK_SECONDS = 0.4
DOUBLE_CLICK_DISTANCE = 4  # in 320x200 frame pixels


@dataclass
class Click:
    button: str      # "left" or "right"
    x: int           # 320x200 frame coordinates of the release
    y: int
    double: bool     # second left click of a double click


_pending: list[Click] = []
show_all = False  # Tab held: show every hotspot's name (when hotspot hints are on)
_last_left: tuple[float, int, int] | None = None


def record(button: str, x: int, y: int, time: float) -> None:
    """Called by the host when a mouse button is released."""
    global _last_left
    double = False
    if button == "left":
        previous = _last_left
        double = (previous is not None and time - previous[0] <= DOUBLE_CLICK_SECONDS
                  and abs(x - previous[1]) <= DOUBLE_CLICK_DISTANCE
                  and abs(y - previous[2]) <= DOUBLE_CLICK_DISTANCE)
        _last_left = None if double else (time, x, y)
    _pending.append(Click(button, x, y, double))


def take() -> list[Click]:
    """Returns and clears the clicks recorded since the last call."""
    clicks = list(_pending)
    _pending.clear()
    return clicks


def clear() -> None:
    global _last_left
    _pending.clear()
    _last_left = None
