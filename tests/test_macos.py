import sys
from unittest.mock import Mock, call

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="requires macOS Quartz")


def test_keypad_and_shortcuts(monkeypatch):
    from digitalpinyin.platforms import macos as mac

    cg = mac.CG
    monkeypatch.setattr(mac, "_frontmost", lambda: 42)
    monkeypatch.setattr(mac, "SECURE_INPUT", lambda: False)
    handle = Mock(return_value=True)
    report = Mock()
    backend = mac.Backend(handle, report)

    def press(code, down=True, flags=0):
        event = cg.CGEventCreateKeyboardEvent(None, code, down)
        cg.CGEventSetFlags(event, flags)
        return backend._tap(None, cg.kCGEventKeyDown if down else cg.kCGEventKeyUp, event, None)

    assert press(88) is None
    assert press(88, False) is None
    assert handle.call_args_list == [call("cancel"), call("6")]
    assert press(22) is not None
    assert press(88, flags=cg.kCGEventFlagMaskCommand) is not None
    assert press(88, False) is not None
    assert handle.call_args_list[-2:] == [call("cancel")] * 2
    monkeypatch.setattr(mac, "SECURE_INPUT", lambda: True)
    assert press(88) is not None
    report.assert_not_called()


def test_output_and_changed_target(monkeypatch):
    from digitalpinyin.platforms import macos as mac

    cg = mac.CG
    backend = mac.Backend(Mock(), Mock())
    backend.target = 71
    monkeypatch.setattr(mac, "_frontmost", lambda: 71)
    monkeypatch.setattr(mac, "SECURE_INPUT", lambda: False)
    monkeypatch.setattr(mac.AX, "AXIsProcessTrusted", lambda: True)
    output = []
    monkeypatch.setattr(cg, "CGEventPost", lambda _, event: output.append(event))
    backend.commit("你𠀀")
    assert len(output) == 4
    assert [cg.CGEventKeyboardGetUnicodeString(event, 8, None, None)[1] for event in output] == list(
        "你你𠀀𠀀"
    )
    assert all(cg.CGEventGetIntegerValueField(e, cg.kCGEventSourceUserData) == mac.MARK for e in output)
    monkeypatch.setattr(mac, "_frontmost", lambda: 72)
    backend.commit("好")
    assert len(output) == 4


def test_numpad_positions_to_candidate_and_commit(monkeypatch):
    from digitalpinyin.composition import Composer
    from digitalpinyin.engine import Engine
    from digitalpinyin.platforms import macos as mac

    monkeypatch.setattr(mac, "_frontmost", lambda: 42)
    monkeypatch.setattr(mac, "SECURE_INPUT", lambda: False)
    composer = Composer(Engine())
    committed = []

    def handle(key):
        result = composer.press(key)
        if result:
            committed.append(result)
        return result is not None

    backend = mac.Backend(handle, pytest.fail)
    cg = mac.CG

    def tap(code):
        for down in (True, False):
            event = cg.CGEventCreateKeyboardEvent(None, code, down)
            cg.CGEventSetFlags(event, cg.kCGEventFlagMaskNumericPad)
            kind = cg.kCGEventKeyDown if down else cg.kCGEventKeyUp
            assert backend._tap(None, kind, event, None) is None

    for code in (88, 86, 86, 91, 88):  # physical keypad 6, 4, 4, 8, 6
        tap(code)
    assert composer.state.digits == "64486"
    assert composer.state.selected.text == "你好"
    tap(76)  # keypad Enter
    tap(89)  # keypad 7 opens punctuation
    tap(82)  # keypad 0 confirms
    assert committed == ["你好", "，"]


def test_held_enter_does_not_repeat_into_target_after_confirmation(monkeypatch):
    from digitalpinyin.platforms import macos as mac

    monkeypatch.setattr(mac, "_frontmost", lambda: 42)
    monkeypatch.setattr(mac, "SECURE_INPUT", lambda: False)
    handle = Mock(side_effect=[True, False])
    backend = mac.Backend(handle, pytest.fail)
    backend.target = 42
    cg = mac.CG
    down = cg.CGEventCreateKeyboardEvent(None, 76, True)
    cg.CGEventSetFlags(down, 0)
    assert backend._tap(None, cg.kCGEventKeyDown, down, None) is None
    cg.CGEventSetIntegerValueField(down, cg.kCGKeyboardEventAutorepeat, 1)
    assert backend._tap(None, cg.kCGEventKeyDown, down, None) is None
    handle.assert_called_once_with("enter")
    up = cg.CGEventCreateKeyboardEvent(None, 76, False)
    assert backend._tap(None, cg.kCGEventKeyUp, up, None) is None
    cg.CGEventSetIntegerValueField(down, cg.kCGKeyboardEventAutorepeat, 0)
    assert backend._tap(None, cg.kCGEventKeyDown, down, None) is down
