"""CoreScanner: EDMC plugin entry point. Detects crackable asteroids from the live frame, ahead of Journal events."""
from __future__ import annotations

import logging
import threading
import time
import tkinter as tk
from pathlib import Path

import config as edmc_config
import myNotebook as nb

from cs_config import CAPTURE_INTERVAL_S, DEBUG_DUMP, DEBUG_DUMP_DIR, DEBUG_DUMP_INTERVAL_S

PLUGIN_NAME = "CoreScanner"
logger = logging.getLogger(f"{edmc_config.appname}.{PLUGIN_NAME}")  # name must match plugin folder

_CONFIG_ENABLED_KEY = "corescanner_enabled"

_stop_event = threading.Event()
_worker_thread: threading.Thread | None = None
_enabled_event = threading.Event()
_enabled_var: tk.BooleanVar | None = None


def _is_enabled() -> bool:
    return _enabled_event.is_set()


def _set_enabled(value: bool) -> None:
    if value:
        _enabled_event.set()
    else:
        _enabled_event.clear()
    edmc_config.config.set(_CONFIG_ENABLED_KEY, value)


def _on_toggle() -> None:
    if _enabled_var is not None:
        _set_enabled(_enabled_var.get())


def plugin_app(parent: tk.Widget) -> tuple[tk.Widget, tk.Widget]:
    global _enabled_var
    _enabled_var = tk.BooleanVar(value=_is_enabled())
    label = nb.Label(parent, text="CoreScanner:")
    checkbox = nb.Checkbutton(
        parent, text="Active", variable=_enabled_var, command=_on_toggle,
    )
    return label, checkbox


def _dump_debug_frame(frame_bgr, debug_masks: dict, dump_dir: Path, prefix: str = "frame") -> None:
    import cv2

    ts = time.strftime("%Y%m%d-%H%M%S")
    cv2.imwrite(str(dump_dir / f"{prefix}_{ts}.png"), frame_bgr)
    glow_mask = debug_masks.get("glow_mask")
    if glow_mask is not None:
        cv2.imwrite(str(dump_dir / f"{prefix}_glow_mask_{ts}.png"), glow_mask)


def _run_loop() -> None:
    from capture import WindowCapture
    from dashboard import dashboard
    from detect import find_crackable_targets
    from overlay import OverlayClient

    capture = WindowCapture()
    overlay = OverlayClient()

    dump_dir = None
    last_dump = 0.0
    if DEBUG_DUMP:
        dump_dir = Path(DEBUG_DUMP_DIR).expanduser()
        dump_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Debug dump enabled, writing to %s", dump_dir)

    capture_open = False
    try:
        while not _stop_event.is_set():
            if not _is_enabled():
                # release screenshare session when toggled off; restarts on next "Active" click
                if capture_open:
                    capture.close()
                    capture_open = False
                    overlay.draw_targets([], capture.size)
                _stop_event.wait(CAPTURE_INTERVAL_S)
                continue
            capture_open = True

            if dashboard.status.get("GuiFocus", 0):  # skip while any menu/panel is open (0 = flight view)
                overlay.draw_targets([], capture.size)
                _stop_event.wait(CAPTURE_INTERVAL_S)
                continue

            frame = capture.grab()
            if frame is not None:
                debug_info: dict = {}
                try:
                    boxes = find_crackable_targets(frame, debug=debug_info)
                except Exception:
                    logger.exception("Detection failed on this frame")
                    boxes = []

                overlay.draw_targets(boxes, capture.size)
                overlay.draw_heartbeat(
                    debug_info.get("candidate_count", 0),
                    debug_info.get("flagged_count", 0),
                )

                if dump_dir is not None:
                    if boxes:  # unthrottled dump on any flagged target, for review
                        try:
                            _dump_debug_frame(frame, debug_info, dump_dir, prefix="flagged")
                        except Exception:
                            logger.exception("Debug dump failed")

                    now = time.monotonic()
                    if now - last_dump >= DEBUG_DUMP_INTERVAL_S:
                        last_dump = now
                        try:
                            _dump_debug_frame(frame, debug_info, dump_dir)
                        except Exception:
                            logger.exception("Debug dump failed")
            _stop_event.wait(CAPTURE_INTERVAL_S)
    finally:
        capture.close()


def plugin_start3(plugin_dir: str) -> str:
    global _worker_thread
    _set_enabled(edmc_config.config.get_bool(_CONFIG_ENABLED_KEY, default=False))
    _stop_event.clear()
    _worker_thread = threading.Thread(target=_run_loop, name="CoreScannerWorker", daemon=True)
    _worker_thread.start()
    logger.info("CoreScanner started")
    return PLUGIN_NAME


def plugin_stop() -> None:
    _stop_event.set()
    if _worker_thread is not None:
        _worker_thread.join(timeout=5)
    logger.info("CoreScanner stopped")
