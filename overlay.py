"""Wrapper around EDMCModernOverlay's legacy-compat Overlay client.

Legacy protocol coords are positions on a virtual 1280x960 canvas, not real
pixels. On ultrawide windows x and y need DIFFERENT scale factors
(win_w/1280, win_h/960 respectively) -- a single uniform scale mispositions
and undersizes markers. w/h are sent as literal real pixel sizes, unscaled.
"""
from __future__ import annotations

import logging

import config as edmc_config
from cs_config import (
    HEARTBEAT_COLOR,
    HEARTBEAT_ID,
    HEARTBEAT_OFFSET_X,
    HEARTBEAT_OFFSET_Y,
    HEARTBEAT_SIZE,
    HEARTBEAT_TTL_S,
    MARKER_COLOR,
    MARKER_FILL,
    MARKER_ID_PREFIX,
    MARKER_TTL_S,
)

logger = logging.getLogger(f"{edmc_config.appname}.CoreScanner")

LEGACY_BASE_WIDTH = 1280.0
LEGACY_BASE_HEIGHT = 960.0


def _legacy_scale_xy(window_size: tuple[int, int]) -> tuple[float, float]:
    win_w, win_h = window_size
    if win_w <= 0 or win_h <= 0:
        return 0.0, 0.0
    return win_w / LEGACY_BASE_WIDTH, win_h / LEGACY_BASE_HEIGHT


MAX_MARKER_SLOTS = 8


class OverlayClient:
    def __init__(self) -> None:
        self._overlay = None
        self._unavailable_logged = False

    def _get_overlay(self):
        if self._overlay is not None:
            return self._overlay
        try:
            from EDMCModernOverlay import edmcoverlay
        except ImportError:
            if not self._unavailable_logged:
                logger.warning("EDMCModernOverlay not found; overlay markers disabled")
                self._unavailable_logged = True
            return None
        self._overlay = edmcoverlay.Overlay()
        self._overlay.connect()
        return self._overlay

    def draw_targets(
        self,
        boxes: list[tuple[int, int, int, int]],
        window_size: tuple[int, int],
    ) -> None:
        """Draw one rect marker per (x, y, w, h) box (window-relative real pixels).

        Call every cycle, even with empty `boxes`: unused marker slots get an
        explicit clear (ttl=0) resent every cycle so a dropped message can't
        leave a stale marker stuck on screen.
        """
        overlay = self._get_overlay()
        if overlay is None:
            return
        scale_x, scale_y = _legacy_scale_xy(window_size)
        if scale_x <= 0 or scale_y <= 0:
            return
        for index, (x, y, w, h) in enumerate(boxes[:MAX_MARKER_SLOTS]):
            shape_id = f"{MARKER_ID_PREFIX}_{index}"
            lx, ly = int(x / scale_x), int(y / scale_y)
            overlay.send_shape(
                shape_id, "rect", MARKER_COLOR, MARKER_FILL,
                lx, ly, int(w), int(h),
                MARKER_TTL_S,
            )
        for index in range(len(boxes), MAX_MARKER_SLOTS):
            shape_id = f"{MARKER_ID_PREFIX}_{index}"
            overlay.send_shape(shape_id, "rect", MARKER_COLOR, MARKER_FILL, 0, 0, 0, 0, 0)

    def draw_heartbeat(self, candidate_count: int, flagged_count: int) -> None:
        """Always-on HUD text near top-left confirming the plugin is alive. Already in legacy canvas coords, unscaled."""
        overlay = self._get_overlay()
        if overlay is None:
            return
        text = f"CoreScanner: {candidate_count} candidates, {flagged_count} flagged"
        overlay.send_message(
            HEARTBEAT_ID, text, HEARTBEAT_COLOR,
            HEARTBEAT_OFFSET_X, HEARTBEAT_OFFSET_Y, HEARTBEAT_TTL_S, HEARTBEAT_SIZE,
        )
