"""Run the integration case only with DIGITALPINYIN_TEST_IBUS=1 on an isolated IBus daemon."""

import os
import sys
import time
from unittest.mock import Mock, call

import pytest

from digitalpinyin.platforms.ibus import Backend, _environment


def test_ibus_protocol_and_queued_commit():
    channel = Mock()
    channel.recv.side_effect = [b"5 space", b"5 6", b"5 enter", b"cancel", b""]
    report = Mock()
    keys = []

    def handle(key):
        keys.append(key)
        if key == "enter":
            backend.commit("你")
        return key in ("6", "enter")

    backend = Backend(handle, report)
    backend._channel = channel
    backend._read(channel)
    backend.commit("stale")
    assert keys == ["space", "6", "enter", "cancel"]
    assert channel.send.call_args_list == [
        call(b"no"),
        call(b"yes"),
        call("5 commit 你".encode()),
        call(b"yes"),
    ]
    report.assert_called_once()
    backend.stop()
    backend.stop()
    channel.close.assert_called_once()


def test_frozen_app_restores_library_path(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    assert "LD_LIBRARY_PATH" not in _environment()
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/system")
    assert _environment()["LD_LIBRARY_PATH"] == "/system"
    assert os.environ["LD_LIBRARY_PATH"] == "/bundle"


@pytest.mark.skipif(
    sys.platform != "linux" or os.environ.get("DIGITALPINYIN_TEST_IBUS") != "1",
    reason="requires a disposable IBus daemon, an initial xkb:us::eng engine and PyGObject",
)
def test_temporary_ibus_engine():
    import gi

    from digitalpinyin.composition import Composer
    from digitalpinyin.engine import Engine

    gi.require_version("IBus", "1.0")
    from gi.repository import GLib, IBus

    IBus.init()
    bus = IBus.Bus()
    assert bus.get_global_engine().get_name() == "xkb:us::eng"
    context = bus.create_input_context("digitalpinyin-test")
    context.set_capabilities(
        IBus.Capabilite.FOCUS | IBus.Capabilite.PREEDIT_TEXT | IBus.Capabilite.LOOKUP_TABLE
    )
    output, pending, errors, candidates = [], [], [], []
    context.connect(
        "update-lookup-table",
        lambda _, table, visible: candidates.append(
            table.get_candidate(table.get_cursor_pos()).get_text()
        ),
    )
    context.connect("commit-text", lambda _, text: output.append(text.get_text()))
    context.focus_in()
    composer = Composer(Engine())

    def handle(key):
        result = composer.press(key)
        if result:
            pending.append(result)
        return result is not None

    def wait_until(condition):
        deadline = time.monotonic() + 2
        while not condition():
            GLib.MainContext.default().iteration(False)
            time.sleep(0.005)
            assert time.monotonic() < deadline

    def press(key, modified=0):
        down = context.process_key_event(key, 29, modified)
        up = context.process_key_event(key, 29, modified | IBus.ModifierType.RELEASE_MASK)
        assert down == up
        return down

    backend = Backend(handle, errors.append)
    try:
        backend.start()
        backend.start()
        assert bus.get_global_engine().get_name().startswith("digitalpinyin-")
        assert not press(IBus.KEY_4)
        assert not press(IBus.KEY_KP_4, IBus.ModifierType.CONTROL_MASK)
        for digit in "64486":
            assert press(IBus.KEY_KP_0 + int(digit))
        assert backend.present(composer.state)
        wait_until(lambda: candidates == ["你好"])
        assert press(IBus.KEY_KP_Enter)
        assert pending == ["你好"]
        backend.commit(pending.pop())
        backend.present(composer.state)
        wait_until(lambda: output == ["你好"])
        assert press(IBus.KEY_KP_6)
        context.focus_out()
        wait_until(lambda: not composer.state.active)
        context.focus_in()
        assert press(IBus.KEY_KP_6)
        context.set_content_type(IBus.InputPurpose.PASSWORD, 0)
        wait_until(lambda: not composer.state.active)
        assert not press(IBus.KEY_KP_4)
        backend.stop()
        assert not errors
        assert bus.get_global_engine().get_name() == "xkb:us::eng"
        backend.start()
        assert bus.set_global_engine("xkb:gb::eng")
        wait_until(lambda: errors)
        backend.stop()
        assert bus.get_global_engine().get_name() == "xkb:gb::eng"
    finally:
        backend.stop()
        context.focus_out()
        bus.set_global_engine("xkb:us::eng")
