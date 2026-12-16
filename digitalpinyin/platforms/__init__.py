"""Only load the desktop integration for the current platform, on demand."""

import os
import sys


def create_backend(handle, report):
    if sys.platform == "darwin":
        from .macos import Backend
    elif sys.platform == "win32":
        from .windows import Backend
    elif sys.platform == "linux":
        session = os.getenv("XDG_SESSION_TYPE")
        if session == "wayland" or (session != "x11" and os.getenv("WAYLAND_DISPLAY")):
            from .ibus import Backend
        else:
            from .linux import Backend
    else:
        raise RuntimeError("当前系统仅支持窗口内试打。")
    return Backend(handle, report)
