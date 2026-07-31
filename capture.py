"""Finds the Elite Dangerous window; pixel capture via portal_capture.py (mss is blacked out on Wayland)."""
from __future__ import annotations

import logging
import re
import subprocess
import time

import numpy as np

import config as edmc_config
from cs_config import GAME_WINDOW_NAME, WINDOW_REFRESH_INTERVAL_S
from portal_capture import PortalScreenCapture

logger = logging.getLogger(f"{edmc_config.appname}.CoreScanner")

_GEOMETRY_RE = re.compile(
    r"Absolute upper-left X:\s+(-?\d+).*?"
    r"Absolute upper-left Y:\s+(-?\d+).*?"
    r"Width:\s+(\d+).*?"
    r"Height:\s+(\d+)",
    re.DOTALL,
)


def find_window_id(name: str = GAME_WINDOW_NAME) -> str | None:
    pattern = re.escape(name)  # xdotool --name is regex; escape parens in window title
    try:
        result = subprocess.run(
            ["xdotool", "search", "--name", pattern],
            capture_output=True, text=True, timeout=2,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        logger.warning("xdotool search failed: %s", exc)
        return None
    ids = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return ids[0] if ids else None


def get_window_geometry(window_id: str) -> dict | None:
    try:
        result = subprocess.run(
            ["xwininfo", "-id", window_id],
            capture_output=True, text=True, timeout=2,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        logger.warning("xwininfo failed: %s", exc)
        return None
    match = _GEOMETRY_RE.search(result.stdout)
    if not match:
        return None
    x, y, w, h = (int(v) for v in match.groups())
    return {"left": x, "top": y, "width": w, "height": h}


class WindowCapture:
    """Tracks the Elite window's geometry and grabs frames of it via the portal."""

    def __init__(self) -> None:
        self._geometry: dict | None = None
        self._last_resolved = 0.0
        self._portal = PortalScreenCapture()
        self._portal_started = False

    def _refresh_geometry(self) -> None:
        now = time.monotonic()
        if self._geometry is not None and now - self._last_resolved < WINDOW_REFRESH_INTERVAL_S:
            return
        self._last_resolved = now
        window_id = find_window_id()
        if window_id is None:
            self._geometry = None
            return
        self._geometry = get_window_geometry(window_id)

    def grab(self) -> np.ndarray | None:
        """Return a BGR frame of the game window, or None if unavailable."""
        self._refresh_geometry()
        if self._geometry is None:
            return None

        if not self._portal_started:
            self._portal_started = True
            if not self._portal.start():
                return None

        monitor_frame = self._portal.pull_frame()
        if monitor_frame is None:
            return None

        mon_x, mon_y = self._portal.stream_position
        mon_h, mon_w = monitor_frame.shape[:2]
        crop_left = self._geometry["left"] - mon_x
        crop_top = self._geometry["top"] - mon_y
        crop_right = crop_left + self._geometry["width"]
        crop_bottom = crop_top + self._geometry["height"]

        crop_left = max(0, min(crop_left, mon_w))
        crop_top = max(0, min(crop_top, mon_h))
        crop_right = max(crop_left, min(crop_right, mon_w))
        crop_bottom = max(crop_top, min(crop_bottom, mon_h))
        if crop_right <= crop_left or crop_bottom <= crop_top:
            return None

        return monitor_frame[crop_top:crop_bottom, crop_left:crop_right]

    def close(self) -> None:
        self._portal.close()
        self._portal_started = False

    @property
    def offset(self) -> tuple[int, int]:
        """Screen-space (left, top) of the last-captured region, or (0, 0)."""
        if self._geometry is None:
            return (0, 0)
        return (self._geometry["left"], self._geometry["top"])

    @property
    def size(self) -> tuple[int, int]:
        """(width, height) of the last-captured region, or (0, 0)."""
        if self._geometry is None:
            return (0, 0)
        return (self._geometry["width"], self._geometry["height"])
