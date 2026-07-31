"""Screen capture via xdg-desktop-portal ScreenCast + PipeWire.

Needed because KDE Plasma Wayland blocks legacy X11 screenshot APIs (mss
returns black), even for XWayland clients. Window enumeration still works
via X11 (see capture.py); only pixel capture needs the portal.

Flow: CreateSession -> SelectSources -> Start (no restore_token persisted,
so screenshare permission is asked every session) -> OpenPipeWireRemote ->
GStreamer pipewiresrc pipeline pulls frames as numpy arrays via appsink.
"""
from __future__ import annotations

import logging
import threading

import config as edmc_config
import dbus
import dbus.mainloop.glib
import gi
import numpy as np

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

logger = logging.getLogger(f"{edmc_config.appname}.CoreScanner")

_glib_loop: GLib.MainLoop | None = None
_dbus_ready = False


def _ensure_dbus_mainloop() -> None:
    global _glib_loop, _dbus_ready
    if _dbus_ready:
        return
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    Gst.init(None)
    _glib_loop = GLib.MainLoop()
    threading.Thread(target=_glib_loop.run, name="CoreScannerGLibLoop", daemon=True).start()
    _dbus_ready = True


class PortalScreenCapture:
    def __init__(self) -> None:
        self._bus: dbus.SessionBus | None = None
        self._screencast = None
        self._session_handle: str | None = None
        self._pipeline = None
        self._appsink = None
        self._token_counter = 0
        self.stream_position: tuple[int, int] = (0, 0)
        self.stream_size: tuple[int, int] = (0, 0)

    def _new_token(self, prefix: str) -> str:
        self._token_counter += 1
        return f"corescanner_{prefix}_{self._token_counter}"

    def _request_path_for_token(self, token: str) -> str:
        unique_name = self._bus.get_unique_name()[1:].replace(".", "_")
        return f"/org/freedesktop/portal/desktop/request/{unique_name}/{token}"

    def _call_and_wait(self, method, *args, extra_options=None, timeout=60) -> dict:
        token = self._new_token("req")
        options = dict(extra_options or {})
        options["handle_token"] = token
        request_path = self._request_path_for_token(token)

        result: dict = {}
        event = threading.Event()

        def on_response(response_code, results):
            result["code"] = int(response_code)
            result["results"] = dict(results)
            event.set()

        sig_match = self._bus.add_signal_receiver(
            on_response, signal_name="Response",
            dbus_interface="org.freedesktop.portal.Request", path=request_path,
        )
        try:
            method(*(list(args) + [options]))
            if not event.wait(timeout):
                raise TimeoutError(f"Timed out waiting for portal response to {method}")
        finally:
            sig_match.remove()

        if result["code"] != 0:
            raise RuntimeError(f"Portal call failed, response code={result['code']}")
        return result["results"]

    def start(self) -> bool:
        _ensure_dbus_mainloop()
        try:
            self._bus = dbus.SessionBus()
            portal = self._bus.get_object(
                "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"
            )
            self._screencast = dbus.Interface(portal, "org.freedesktop.portal.ScreenCast")

            session_token = self._new_token("session")
            res = self._call_and_wait(
                self._screencast.CreateSession,
                extra_options={"session_handle_token": session_token},
            )
            self._session_handle = res["session_handle"]

            select_options = {
                "types": dbus.UInt32(1),  # MONITOR
                "multiple": False,
                "cursor_mode": dbus.UInt32(1),  # hidden
                "persist_mode": dbus.UInt32(0),  # do not persist -- always ask
            }
            self._call_and_wait(
                self._screencast.SelectSources, self._session_handle,
                extra_options=select_options,
            )

            res = self._call_and_wait(self._screencast.Start, self._session_handle, "")

            stream = res["streams"][0]
            node_id = int(stream[0])
            stream_props = dict(stream[1])
            position = stream_props.get("position")
            size = stream_props.get("size")
            self.stream_position = (int(position[0]), int(position[1])) if position else (0, 0)
            self.stream_size = (int(size[0]), int(size[1])) if size else (0, 0)

            fd = self._screencast.OpenPipeWireRemote(self._session_handle, {}).take()

            pipeline_str = (
                f"pipewiresrc fd={fd} path={node_id} ! videoconvert ! "
                f"video/x-raw,format=BGR ! appsink name=sink emit-signals=false "
                f"sync=false max-buffers=1 drop=true"
            )
            self._pipeline = Gst.parse_launch(pipeline_str)
            self._appsink = self._pipeline.get_by_name("sink")
            self._pipeline.set_state(Gst.State.PLAYING)

            logger.info(
                "Portal screen capture started: node_id=%d monitor_pos=%s monitor_size=%s",
                node_id, self.stream_position, self.stream_size,
            )
            return True
        except Exception:
            logger.exception("Portal screen capture setup failed")
            self.close()
            return False

    def pull_frame(self) -> np.ndarray | None:
        if self._appsink is None:
            return None
        sample = self._appsink.emit("pull-sample")
        if sample is None:
            return None
        buf = sample.get_buffer()
        caps = sample.get_caps()
        struct = caps.get_structure(0)
        width = struct.get_value("width")
        height = struct.get_value("height")

        success, mapinfo = buf.map(Gst.MapFlags.READ)
        if not success:
            return None
        try:
            arr = np.frombuffer(mapinfo.data, dtype=np.uint8)
            expected = width * height * 3
            if arr.size < expected:
                return None
            return arr[:expected].reshape((height, width, 3)).copy()
        finally:
            buf.unmap(mapinfo)

    def close(self) -> None:
        if self._pipeline is not None:
            self._pipeline.set_state(Gst.State.NULL)
            self._pipeline = None
        self._appsink = None
        if self._session_handle is not None and self._bus is not None:
            try:
                session_obj = self._bus.get_object(
                    "org.freedesktop.portal.Desktop", self._session_handle
                )
                dbus.Interface(session_obj, "org.freedesktop.portal.Session").Close()
            except Exception:
                pass
            self._session_handle = None
