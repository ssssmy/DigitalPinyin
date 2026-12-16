"""Windows keypad interception and Unicode input, driven by Qt's message loop."""

import ctypes as ct
import sys
from collections.abc import Callable
from ctypes.wintypes import HWND, LPARAM, WPARAM

from PySide6.QtCore import QTimer

WH_KEYBOARD_LL = 13
LLKHF_EXTENDED = 0x01
LLKHF_INJECTED = 0x10
LLKHF_ALTDOWN = 0x20
LLKHF_UP = 0x80
VK_RETURN = 0x0D
VK_NUMLOCK = 0x90
MODIFIERS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, left/right Windows
KEYS = {
    **{0x60 + i: str(i) for i in range(10)},
    0x6A: "multiply",
    0x6B: "plus",
    0x6D: "minus",
    0x6E: "decimal",
    0x6F: "divide",
    0x08: "backspace",
    0x1B: "escape",
    0x20: "space",
}

# Use fixed-width Win32 fields even when running the packet tests on Unix.
DWORD = ct.c_uint32
WORD = ct.c_uint16
ULONG_PTR = ct.c_size_t


class _KeyEvent(ct.Structure):
    _fields_ = [("vk", DWORD), ("scan", DWORD), ("flags", DWORD), ("time", DWORD), ("extra", ULONG_PTR)]


class _GuiThreadInfo(ct.Structure):
    _fields_ = [
        ("size", DWORD),
        ("flags", DWORD),
        ("active", HWND),
        ("focus", HWND),
        ("capture", HWND),
        ("menu", HWND),
        ("move", HWND),
        ("caret", HWND),
        ("rect", ct.c_int32 * 4),
    ]


class _KeyboardInput(ct.Structure):
    _fields_ = [("vk", WORD), ("scan", WORD), ("flags", DWORD), ("time", DWORD), ("extra", ULONG_PTR)]


class _InputData(ct.Union):
    # SendInput requires the full INPUT size, including its larger MOUSEINPUT variant.
    class _MouseInput(ct.Structure):
        _fields_ = [
            ("x", ct.c_int32),
            ("y", ct.c_int32),
            ("data", DWORD),
            ("flags", DWORD),
            ("time", DWORD),
            ("extra", ULONG_PTR),
        ]

    _fields_ = [("keyboard", _KeyboardInput), ("mouse", _MouseInput)]


class _Input(ct.Structure):
    _fields_ = [("kind", DWORD), ("data", _InputData)]


def _unicode_inputs(text: str):
    raw = text.encode("utf-16-le")
    # One down/up pair per UTF-16 code unit, including both halves of a surrogate pair.
    events = (_Input * len(raw))()
    for offset in range(0, len(raw), 2):
        unit = raw[offset] | (raw[offset + 1] << 8)
        for i, flags in enumerate((0x04, 0x06)):  # KEYEVENTF_UNICODE, with KEYEVENTF_KEYUP on release
            event = events[offset + i]
            event.kind = 1  # INPUT_KEYBOARD
            event.data.keyboard = _KeyboardInput(0, unit, flags)
    return events


def _user32():
    api = ct.WinDLL("user32", use_last_error=True)
    signatures = {
        "SetWindowsHookExW": (ct.c_void_p, ct.c_int, ct.c_void_p, ct.c_void_p, DWORD),
        "UnhookWindowsHookEx": (ct.c_int, ct.c_void_p),
        "CallNextHookEx": (LPARAM, ct.c_void_p, ct.c_int, WPARAM, LPARAM),
        "GetKeyState": (ct.c_short, ct.c_int),
        "GetAsyncKeyState": (ct.c_short, ct.c_int),
        "GetGUIThreadInfo": (ct.c_int, DWORD, ct.POINTER(_GuiThreadInfo)),
        "GetWindowLongW": (ct.c_int32, HWND, ct.c_int),
        "GetClassNameW": (ct.c_int, HWND, ct.c_wchar_p, ct.c_int),
        "SendInput": (ct.c_uint, ct.c_uint, ct.POINTER(_Input), ct.c_int),
    }
    for name, (result, *args) in signatures.items():
        func = getattr(api, name)
        func.restype = result
        func.argtypes = args
    return api


class Backend:
    """Call start and stop on the Qt GUI thread, which also receives the hook callbacks."""

    def __init__(self, handle: Callable[[str], bool], report: Callable[[str], None]):
        self._handle = handle
        self._report = report
        self._hook = None
        self._target = None
        self._held = set()
        self._timer = QTimer()
        self._timer.timeout.connect(self._check_focus)

    def start(self) -> None:
        if self._hook:
            return
        if sys.platform != "win32":
            raise RuntimeError("此输入模式仅支持 Windows。")
        self._api = _user32()
        module = ct.WinDLL("kernel32").GetModuleHandleW
        module.argtypes = [ct.c_wchar_p]
        module.restype = ct.c_void_p
        # The callback needs a strong reference until the hook has been removed.
        self._callback = ct.WINFUNCTYPE(LPARAM, ct.c_int, WPARAM, LPARAM)(self._on_key)
        self._hook = self._api.SetWindowsHookExW(WH_KEYBOARD_LL, self._callback, module(None), 0)
        if not self._hook:
            raise RuntimeError(f"无法启用 Windows 小键盘输入（错误 {ct.get_last_error()}）。")
        self._timer.start(120)

    def stop(self) -> None:
        self._timer.stop()
        if self._hook:
            self._api.UnhookWindowsHookEx(self._hook)
            self._hook = None
        self._target = None
        self._held.clear()

    def _focus(self):
        info = _GuiThreadInfo(ct.sizeof(_GuiThreadInfo))
        if not self._api.GetGUIThreadInfo(0, ct.byref(info)) or not info.focus or info.flags & 0x1E:
            return None  # No keyboard focus, or the foreground window is in menu/move mode.
        # Only standard Win32 edit controls advertise ES_PASSWORD in their window styles.
        if self._api.GetWindowLongW(info.focus, -16) & 0x20:
            name = ct.create_unicode_buffer(128)
            self._api.GetClassNameW(info.focus, name, len(name))
            if name.value.lower() == "edit" or name.value.lower().startswith("richedit"):
                return None
        return info.active, info.focus

    def _cancel(self) -> None:
        self._target = None
        self._handle("cancel")

    def _check_focus(self) -> None:
        if self._target and self._focus() != self._target:
            self._cancel()

    def _on_key(self, code: int, message: int, data: int) -> int:
        if code == 0 and self._hook:
            try:
                if self._dispatch(_KeyEvent.from_address(data)):
                    return 1
            except Exception:  # noqa: BLE001
                # Never block ordinary input or propagate Python exceptions through a native callback.
                self.stop()
                self._report("Windows 小键盘输入异常，已自动关闭。")
        return self._api.CallNextHookEx(None, code, message, data)

    def _dispatch(self, event: _KeyEvent) -> bool:
        if event.flags & LLKHF_INJECTED:
            return False
        extended = bool(event.flags & LLKHF_EXTENDED)
        # Match by physical key even if Num Lock changes before release.
        physical = (event.scan or -event.vk, extended)
        if physical in self._held:
            if event.flags & LLKHF_UP:
                self._held.remove(physical)
            return True  # Also swallow auto-repeat to prevent duplicate commits.
        if event.flags & LLKHF_UP:
            return False
        key = "enter" if event.vk == VK_RETURN and extended else KEYS.get(event.vk)
        if (
            not key
            or ((key.isdigit() or key == "decimal") and not self._api.GetKeyState(VK_NUMLOCK) & 1)
            or event.flags & LLKHF_ALTDOWN
            or any(self._api.GetAsyncKeyState(vk) & 0x8000 for vk in MODIFIERS)
        ):
            self._cancel()
            return False
        target = self._focus()
        if target != self._target and self._target:
            self._cancel()
        if not target or not self._handle(key):
            return False
        self._target = target
        self._held.add(physical)
        return True

    def commit(self, text: str) -> None:
        if not text:
            return
        if not self._hook or not self._target or self._focus() != self._target:
            raise RuntimeError("输入焦点已改变，已取消上屏。")
        events = _unicode_inputs(text)
        if self._api.SendInput(len(events), events, ct.sizeof(_Input)) != len(events):
            raise RuntimeError("无法输入文字，请检查目标应用是否以管理员权限运行。")
