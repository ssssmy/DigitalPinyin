"""Win32 hook decisions and Unicode packets can be checked without a Windows desktop."""

import ctypes as ct
import sys
from unittest.mock import Mock, call

import pytest

from digitalpinyin.platforms import windows as win


@pytest.fixture()
def backend():
    result = win.Backend(Mock(return_value=True), Mock())
    result._hook = 1
    result._api = Mock()
    result._api.GetKeyState.return_value = 1
    result._api.GetAsyncKeyState.return_value = 0
    result._api.GetWindowLongW.return_value = 0

    def foreground(_, pointer):
        ct.cast(pointer, ct.POINTER(win._GuiThreadInfo)).contents.focus = 42
        return True

    result._api.GetGUIThreadInfo.side_effect = foreground
    return result


@pytest.mark.parametrize(
    ("vk", "key"),
    [(0x60 + i, str(i)) for i in range(10)]
    + [
        (0x6A, "multiply"),
        (0x6B, "plus"),
        (0x6D, "minus"),
        (0x6E, "decimal"),
        (0x6F, "divide"),
        (0x08, "backspace"),
        (0x1B, "escape"),
        (0x20, "space"),
    ],
)
def test_mapped_key_and_paired_release(backend, vk, key):
    assert backend._dispatch(win._KeyEvent(vk, 45))
    assert backend._dispatch(win._KeyEvent(vk, 45))  # repeat
    assert backend._dispatch(win._KeyEvent(vk, 45, win.LLKHF_UP))
    assert not backend._dispatch(win._KeyEvent(vk, 45, win.LLKHF_UP))
    backend._handle.assert_called_once_with(key)


def test_only_extended_enter_is_mapped(backend):
    assert not backend._dispatch(win._KeyEvent(win.VK_RETURN, 28))
    assert backend._dispatch(win._KeyEvent(win.VK_RETURN, 28, win.LLKHF_EXTENDED))
    assert not backend._dispatch(win._KeyEvent(win.VK_RETURN, 28, win.LLKHF_UP))
    assert backend._dispatch(win._KeyEvent(win.VK_RETURN, 28, win.LLKHF_UP | win.LLKHF_EXTENDED))
    assert backend._handle.call_args_list == [call("cancel"), call("enter")]


def test_shortcuts_number_row_and_numlock_off_are_passed_through(backend):
    assert not backend._dispatch(win._KeyEvent(0x32))
    assert not backend._dispatch(win._KeyEvent(0x62, 0, win.LLKHF_ALTDOWN))
    backend._api.GetAsyncKeyState.return_value = -32768
    assert not backend._dispatch(win._KeyEvent(0x62))
    backend._api.GetAsyncKeyState.return_value = 0
    backend._api.GetKeyState.return_value = 0
    assert not backend._dispatch(win._KeyEvent(0x62))
    assert backend._handle.call_args_list == [call("cancel")] * 4


def test_synthetic_input_and_unconsumed_keys_reach_next_hook(backend):
    event = win._KeyEvent(0x62, 0, win.LLKHF_INJECTED)
    backend._api.CallNextHookEx.return_value = 55
    assert backend._on_key(0, 0x100, ct.addressof(event)) == 55
    assert backend._on_key(-1, 0x100, 0) == 55
    backend._handle.assert_not_called()
    backend._handle.return_value = False
    assert not backend._dispatch(win._KeyEvent(0x20))
    assert not backend._dispatch(win._KeyEvent(0x20, 0, win.LLKHF_UP))


def test_sensitive_edit_and_changed_focus_block_commit(backend):
    assert backend._dispatch(win._KeyEvent(0x62))
    backend._api.GetWindowLongW.return_value = 0x20
    backend._api.GetClassNameW.side_effect = lambda _, name, size: setattr(name, "value", "Edit")
    with pytest.raises(RuntimeError, match="焦点"):
        backend.commit("你")
    backend._check_focus()
    assert not backend._dispatch(win._KeyEvent(0x63))
    assert backend._handle.call_args_list == [call("2"), call("cancel")]
    backend._api.SendInput.assert_not_called()


def test_unicode_commit_and_rejected_input(backend):
    assert backend._dispatch(win._KeyEvent(0x62))
    backend._api.SendInput.return_value = 6
    backend.commit("你𠀀")
    count, packets, size = backend._api.SendInput.call_args.args
    assert count == 6
    assert size == (40 if ct.sizeof(ct.c_void_p) == 8 else 28)
    assert all(p.kind == 1 and p.data.keyboard.vk == 0 for p in packets)
    assert [p.data.keyboard.scan for p in packets] == [0x4F60, 0x4F60, 0xD840, 0xD840, 0xDC00, 0xDC00]
    assert [p.data.keyboard.flags for p in packets] == [4, 6] * 3
    backend._api.SendInput.return_value = 0
    with pytest.raises(RuntimeError, match="无法输入"):
        backend.commit("你")


def test_hook_error_stops_and_fails_open(backend):
    event = win._KeyEvent(0x62)
    backend._handle.side_effect = ValueError
    backend._api.CallNextHookEx.return_value = 88
    assert backend._on_key(0, 0x100, ct.addressof(event)) == 88
    backend.stop()
    backend._api.UnhookWindowsHookEx.assert_called_once_with(1)
    backend._report.assert_called_once()


@pytest.mark.skipif(sys.platform != "win32", reason="requires native Win32")
def test_load_native_functions():
    assert win._user32().GetKeyState(win.VK_NUMLOCK) is not None
