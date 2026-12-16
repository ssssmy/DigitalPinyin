"""X11 passive grabs, attached to Qt's event loop. No device-file access."""

import os
from collections import deque
from contextlib import suppress
from struct import unpack_from

from PySide6.QtCore import QMimeData, QSocketNotifier, QTimer
from PySide6.QtGui import QGuiApplication
from Xlib import XK, X, display, error
from Xlib.ext import ge, xinput

KEYPAD = {
    **{XK.XK_KP_0 + digit: str(digit) for digit in range(10)},
    XK.XK_KP_Enter: "enter",
    XK.XK_KP_Add: "plus",
    XK.XK_KP_Subtract: "minus",
    XK.XK_KP_Multiply: "multiply",
    XK.XK_KP_Divide: "divide",
    XK.XK_KP_Decimal: "decimal",
    XK.XK_KP_Separator: "decimal",
}
EDIT = {XK.XK_space: "space", XK.XK_BackSpace: "backspace", XK.XK_Escape: "escape"}


def _keycodes(server, symbols):
    # E.g. KP_Decimal can be the second symbol of KP_Delete, in addition
    # to a dedicated decimal key. Never use keycode zero (X.AnyKey).
    return {
        code: name
        for symbol, name in symbols.items()
        for code, level in server.keysym_to_keycodes(symbol)
        if code and level < 2
    }


def _snapshot(source):
    backup = QMimeData()
    if source is not None:
        # Request MIME types only. Other X11 selection targets include
        # control operations (e.g. DELETE) and are not clipboard data.
        for kind in source.formats():
            if "/" in kind:
                backup.setData(kind, source.data(kind))
        if source.hasText() and not backup.hasText():
            backup.setText(source.text())
        if source.hasImage():
            backup.setImageData(source.imageData())
    return backup


class Backend:
    def __init__(self, handle, report):
        self.handle = handle
        self.report = report
        self._server = self._notifier = None
        self._target = self._held = None
        self._editing = False
        self._pending = deque()
        self._temporary = self._backup = None
        self._focus_timer = QTimer()
        self._focus_timer.timeout.connect(self._pump)
        self._paste_timer = QTimer()
        self._paste_timer.setSingleShot(True)
        self._paste_timer.timeout.connect(self._paste)
        self._restore_timer = QTimer()
        self._restore_timer.setSingleShot(True)
        self._restore_timer.timeout.connect(self._restore)

    def start(self):
        if self._server is not None:
            return
        if (
            os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
            or os.environ.get("WAYLAND_DISPLAY")
            or QGuiApplication.platformName().startswith("wayland")
        ):
            raise RuntimeError("Wayland 下可在窗口内试打。全局输入请切换至 X11（Xorg）会话。")
        try:
            self._server = server = display.Display()
            self._root = server.screen().root
            if not server.has_extension("XTEST"):
                raise RuntimeError("当前 X11 会话缺少 XTEST，无法输入文字。")
            num = server.keysym_to_keycode(XK.XK_Num_Lock)
            self._num = next(
                (
                    1 << i
                    for i, codes in enumerate(server.get_modifier_mapping())
                    if num and num in codes
                ),
                0,
            )
            self._ctrl = server.keysym_to_keycode(XK.XK_Control_L)
            self._v = server.keysym_to_keycode(XK.XK_v)
            self._keypad = _keycodes(server, KEYPAD)
            self._edit = _keycodes(server, EDIT)
            digits = set(self._keypad.values())
            if not all((self._num, self._ctrl, self._v)) or not digits.issuperset("0123456789"):
                raise RuntimeError("当前 X11 键盘布局缺少数字小键盘、Num Lock 或粘贴快捷键。")
            self._masks = (self._num, self._num | X.LockMask)
            self._xi = (
                server.has_extension(xinput.extname) and server.xinput_query_version().major_version >= 2
            )
            self._grabs(self._keypad, True)
            self._notifier = QSocketNotifier(server.fileno(), QSocketNotifier.Type.Read)
            self._notifier.activated.connect(self._pump)
            self._pump()  # sync() can already have buffered a key event
        except Exception as exc:
            self.stop()
            if isinstance(exc, RuntimeError):
                raise
            raise RuntimeError("无法连接 X11，请在本地 Xorg 桌面会话中重试。") from exc

    def stop(self):
        self._focus_timer.stop()
        self._paste_timer.stop()
        self._restore_timer.stop()
        self._pending.clear()
        if self._notifier is not None:
            self._notifier.setEnabled(False)
            self._notifier.deleteLater()
            self._notifier = None
        if self._server is not None:
            # Closing our dedicated connection also releases any active or
            # partially registered grab, including after a startup conflict.
            with suppress(Exception):
                self._server.close()
            self._server = None
        self._target = self._held = None
        self._editing = False
        self._restore()

    def _grabs(self, keys, enable):
        failure = error.CatchError()
        for code in keys:
            for mask in self._masks:
                if enable:
                    self._root.grab_key(
                        code, mask, False, X.GrabModeAsync, X.GrabModeSync, onerror=failure
                    )
                else:
                    self._root.ungrab_key(code, mask)
        self._server.sync()
        if failure.get_error():
            raise RuntimeError("按键已被其他程序占用，请关闭冲突的快捷键后重试。")

    def _watch(self, enable):
        # Only observe an interruption while a candidate list is open.
        # No other keystroke is decoded, retained or forwarded to the engine.
        if self._xi:
            mask = xinput.RawKeyPressMask | xinput.RawButtonPressMask if enable else 0
            self._root.xinput_select_events([(xinput.AllMasterDevices, mask)])

    def _set_editing(self, enabled):
        if self._editing == enabled:
            return
        self._editing = enabled
        self._watch(enabled)
        self._grabs(self._edit, enabled)
        if enabled:
            self._focus_timer.start(150)
        else:
            self._focus_timer.stop()

    def _cancel(self):
        self._target = None
        self.handle("cancel")
        self._set_editing(False)

    def _pump(self):
        server = self._server
        if server is None:
            return
        try:
            if self._editing and (
                not self.handle("active") or server.get_input_focus().focus != self._target
            ):
                self._cancel()
            while server.pending_events():
                event = server.next_event()
                if event.type == X.KeyPress:
                    self._press(event)
                elif event.type == X.KeyRelease:
                    if self._held == event.detail:
                        self._held = None
                    server.allow_events(X.SyncKeyboard, event.time)
                elif event.type == ge.GenericEventCode and self._editing:
                    if event.evtype == xinput.RawButtonPress:
                        self._cancel()
                    elif event.evtype == xinput.RawKeyPress:
                        # XI_RawEvent detail follows CARD16 deviceid and CARD32 time.
                        code = unpack_from("=I", event.data, 6)[0]
                        if code not in self._keypad and code not in self._edit:
                            self._cancel()
                server.flush()
            if self._pending and self._held is None and not self._paste_timer.isActive():
                self._paste_timer.start(0)
        except Exception as exc:  # noqa: BLE001 - always release a synchronous X grab
            self.stop()
            self.report(
                str(exc) if isinstance(exc, RuntimeError) else "X11 按键转换已停止，请重新开启。"
            )

    def _press(self, event):
        server = self._server
        focus = server.get_input_focus().focus
        if self._editing and self._target != focus:
            self._cancel()
        self._target = focus
        key = self._keypad.get(event.detail) or self._edit.get(event.detail)
        if key and (event.state & 0xFF) in self._masks and self.handle(key):
            self._held = self._held or event.detail
            self._set_editing(self.handle("active"))
            server.allow_events(X.SyncKeyboard, event.time)
        else:
            # Replay delivers the original event, including modifiers, to
            # the focused app and ends this grab. No synthetic duplicate.
            self._held = None
            if self._editing:
                self._cancel()
            server.allow_events(X.ReplayKeyboard, event.time)

    def commit(self, text):
        if self._server is not None and self._target is not None and text:
            self._pending.append((self._target, text))
            if not self._paste_timer.isActive():
                self._paste()

    def _paste(self):
        # The grab ends at key release, at which point _pump retries any
        # queued commit. Until then Ctrl+V would be delivered to us.
        if not self._pending or self._held is not None:
            return
        try:
            target, text = self._pending.popleft()
            server = self._server
            if server.get_input_focus().focus != target:
                return
            clipboard = QGuiApplication.clipboard()
            backup = self._backup if self._owns_temporary(clipboard) else _snapshot(clipboard.mimeData())
            # Reading an external clipboard can take time. Recheck the
            # destination and do not combine a paste with another shortcut.
            if (
                self._root.query_pointer().mask & 0xFF
            ) not in self._masks or server.get_input_focus().focus != target:
                return
            self._backup = backup
            self._temporary = QMimeData()
            self._temporary.setText(text)
            clipboard.setMimeData(self._temporary)
            self._restore_timer.start(240)
            if self._editing:
                self._watch(False)
            for kind, code in (
                (X.KeyPress, self._ctrl),
                (X.KeyPress, self._v),
                (X.KeyRelease, self._v),
                (X.KeyRelease, self._ctrl),
            ):
                server.xtest_fake_input(kind, code)
            if self._editing:
                self._watch(True)
            server.flush()
            self._paste_timer.start(90)
        except Exception:  # noqa: BLE001 - Qt callback, release grabs and restore clipboard
            self.stop()
            self.report("无法粘贴文字，请检查 X11 剪贴板和键盘，再重新开启。")
        finally:
            # Synchronous X replies may have buffered events inside python-xlib,
            # in which case the socket notifier won't see any new data.
            self._pump()

    def _owns_temporary(self, clipboard):
        return (
            self._temporary is not None
            and clipboard.ownsClipboard()
            and clipboard.mimeData() is self._temporary
        )

    def _restore(self):
        if self._temporary is None:
            return
        clipboard = QGuiApplication.clipboard()
        if self._owns_temporary(clipboard):
            if self._backup.formats():
                clipboard.setMimeData(self._backup)
            else:
                clipboard.clear()
        self._temporary = self._backup = None
