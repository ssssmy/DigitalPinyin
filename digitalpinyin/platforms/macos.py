"""A session-level event tap on Qt's main run loop. Never request access on startup."""

import ctypes

import ApplicationServices as AX
import CoreFoundation as CF
import Quartz as CG
from AppKit import NSWorkspace

# Physical key codes, from Carbon/Events.h. The number row uses different codes.
KEYS = {
    **dict(zip((82, 83, 84, 85, 86, 87, 88, 89, 91, 92), "0123456789")),
    65: "decimal",
    67: "multiply",
    69: "plus",
    75: "divide",
    76: "enter",
    78: "minus",
    49: "space",
    51: "backspace",
    53: "escape",
}
MODIFIED = (
    CG.kCGEventFlagMaskCommand
    | CG.kCGEventFlagMaskControl
    | CG.kCGEventFlagMaskAlternate
    | CG.kCGEventFlagMaskShift
)
MARK = 0x44505939
SECURE_INPUT = ctypes.CDLL(
    "/System/Library/Frameworks/Carbon.framework/Carbon"
).IsSecureEventInputEnabled
SECURE_INPUT.restype = ctypes.c_bool
SECURE_INPUT.argtypes = []


def _frontmost():
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return app.processIdentifier() if app else None


class Backend:
    def __init__(self, handle, report):
        self.handle = handle
        self.report = report
        self.tap = self.source = None
        self.target = None
        self.held = set()

    def start(self):
        if self.tap is not None:
            return
        if not AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True}):
            raise PermissionError("请在「隐私与安全性 → 辅助功能」允许此应用，授权后重新开启。")
        events = (
            CG.kCGEventKeyDown,
            CG.kCGEventKeyUp,
            CG.kCGEventLeftMouseDown,
            CG.kCGEventRightMouseDown,
        )
        self.tap = CG.CGEventTapCreate(
            CG.kCGSessionEventTap,
            CG.kCGHeadInsertEventTap,
            CG.kCGEventTapOptionDefault,
            sum(1 << event for event in events),
            self._tap,
            None,
        )
        if self.tap is None:
            raise PermissionError("无法使用键盘。请检查辅助功能和输入监控权限，退出后重新打开应用。")
        self.source = CF.CFMachPortCreateRunLoopSource(None, self.tap, 0)
        CF.CFRunLoopAddSource(CF.CFRunLoopGetMain(), self.source, CF.kCFRunLoopCommonModes)
        CG.CGEventTapEnable(self.tap, True)

    def stop(self):
        if self.tap is not None:
            CG.CGEventTapEnable(self.tap, False)
            if self.source is not None:
                CF.CFRunLoopRemoveSource(CF.CFRunLoopGetMain(), self.source, CF.kCFRunLoopCommonModes)
            CF.CFMachPortInvalidate(self.tap)
            self.tap = self.source = None
        self.target = None
        self.held.clear()

    def _tap(self, proxy, kind, event, refcon):
        try:
            if kind in (CG.kCGEventTapDisabledByTimeout, CG.kCGEventTapDisabledByUserInput):
                self.report("系统已暂停键盘转换，请重新开启。")
                return event
            if kind in (CG.kCGEventLeftMouseDown, CG.kCGEventRightMouseDown):
                self.target = None
                self.handle("cancel")
                return event
            if CG.CGEventGetIntegerValueField(event, CG.kCGEventSourceUserData) == MARK:
                return event
            code = CG.CGEventGetIntegerValueField(event, CG.kCGKeyboardEventKeycode)
            if kind == CG.kCGEventKeyUp:
                if code in self.held:
                    self.held.discard(code)
                    return None
                return event
            # A consumed Enter or Backspace must not reach the target on repeat
            # after the candidate window has closed.
            if code in self.held and CG.CGEventGetIntegerValueField(event, CG.kCGKeyboardEventAutorepeat):
                return None
            key = KEYS.get(code)
            if key is None or CG.CGEventGetFlags(event) & MODIFIED or SECURE_INPUT():
                self.handle("cancel")
                return event
            pid = _frontmost()
            if self.target != pid:
                self.handle("cancel")
                self.target = pid
            if pid and self.handle(key):
                self.held.add(code)
                return None
        except Exception:  # noqa: BLE001
            # Never allow a Python exception through the native callback boundary.
            self.report("小键盘转换已停止，请重新开启。")
        return event

    def commit(self, text):
        if not self.target or self.target != _frontmost() or SECURE_INPUT():
            return
        if not AX.AXIsProcessTrusted():
            raise RuntimeError("辅助功能权限已关闭，请授权后重新开启。")
        for char in text:
            units = len(char.encode("utf-16-le")) // 2
            for down in (True, False):
                event = CG.CGEventCreateKeyboardEvent(None, 0, down)
                CG.CGEventSetFlags(event, 0)
                CG.CGEventSetIntegerValueField(event, CG.kCGEventSourceUserData, MARK)
                CG.CGEventKeyboardSetUnicodeString(event, units, char)
                CG.CGEventPost(CG.kCGSessionEventTap, event)
