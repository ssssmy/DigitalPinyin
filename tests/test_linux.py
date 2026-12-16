"""XTEST integration, opt in on a disposable Xvfb display only.

xvfb-run -a env DIGITALPINYIN_TEST_X11=1 QT_QPA_PLATFORM=xcb python -m pytest tests/test_linux.py
"""

import os
import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or os.environ.get("DIGITALPINYIN_TEST_X11") != "1",
    reason="Synthetic keyboard test requires a private Xvfb server",
)


def test_x11_keypad():
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit
    from Xlib import XK, X, display

    from digitalpinyin.controller import Controller
    from digitalpinyin.engine import Engine
    from digitalpinyin.platforms.linux import Backend
    from digitalpinyin.widgets import Overlay

    app = QApplication.instance() or QApplication([])
    target = QLineEdit()
    target.show()
    target.activateWindow()
    target.setFocus()
    server = display.Display()
    server.set_input_focus(int(target.winId()), X.RevertToParent, X.CurrentTime)
    server.sync()
    QTest.qWait(40)
    assert target.hasFocus()
    controller = Controller(Engine())
    overlay = Overlay()
    controller.preview.connect(overlay.present)
    preview = []
    failures = []
    controller.preview.connect(preview.append)
    controller.switched.connect(lambda _, message: failures.append(message) if message else None)

    def type_keys(*symbols):
        for symbol in symbols:
            code = server.keysym_to_keycode(symbol)
            assert code
            server.xtest_fake_input(X.KeyPress, code)
            server.xtest_fake_input(X.KeyRelease, code)
        server.sync()
        QTest.qWait(60)
        assert not failures

    try:
        if not server.screen().root.query_pointer().mask & X.Mod2Mask:
            type_keys(XK.XK_Num_Lock)
        type_keys(XK.XK_KP_6)
        assert target.text() == "6"
        controller.set_enabled(True)
        assert controller.enabled, failures
        with pytest.raises(RuntimeError, match="占用"):
            Backend(lambda _: False, pytest.fail).start()
        app.clipboard().setText("original")
        type_keys(XK.XK_4, XK.XK_KP_Add)
        assert target.text() == "64+"
        type_keys(XK.XK_KP_6, XK.XK_KP_4, XK.XK_KP_4, XK.XK_KP_8, XK.XK_KP_6)
        assert preview[-1].digits == "64486"
        assert preview[-1].selected.text == "你好"
        assert overlay.isVisible() and target.hasFocus()
        assert target.text() == "64+"
        type_keys(XK.XK_KP_Enter)
        assert target.text() == "64+你好"
        assert not overlay.isVisible()
        QTest.qWait(300)
        assert app.clipboard().text() == "original"

        type_keys(XK.XK_KP_6, XK.XK_KP_4, XK.XK_BackSpace)
        assert preview[-1].digits == "6"
        type_keys(XK.XK_Escape, XK.XK_space)
        assert not preview[-1].active
        assert target.text() == "64+你好 "
        type_keys(XK.XK_KP_2, XK.XK_a)
        assert not preview[-1].active
        assert target.text() == "64+你好 a"
        type_keys(XK.XK_KP_6, XK.XK_KP_4, XK.XK_space)
        assert target.text().endswith("你")
        app.clipboard().setText("new content")
        QTest.qWait(300)
        assert app.clipboard().text() == "new content"

        type_keys(XK.XK_Num_Lock, XK.XK_KP_4)
        assert not controller.handle("active")
        type_keys(XK.XK_Num_Lock)
        type_keys(XK.XK_KP_2)
        assert controller.handle("active")
        server.set_input_focus(server.screen().root, X.RevertToParent, X.CurrentTime)
        server.sync()
        QTest.qWait(250)
        assert not controller.handle("active")
        server.set_input_focus(int(target.winId()), X.RevertToParent, X.CurrentTime)
        server.sync()
        controller.set_enabled(False)
        target.clear()
        type_keys(XK.XK_KP_4)
        assert target.text() == "4"
    finally:
        controller.set_enabled(False)
        overlay.close()
        target.close()
        server.close()


def test_wayland_guard(monkeypatch):
    from digitalpinyin.platforms.linux import Backend

    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    backend = Backend(lambda _: False, pytest.fail)
    with pytest.raises(RuntimeError, match="Wayland"):
        backend.start()
    backend.stop()
