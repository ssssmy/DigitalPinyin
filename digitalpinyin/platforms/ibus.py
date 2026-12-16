"""Wayland support via a temporary engine on the user's existing IBus session."""

import json
import os
import socket
import subprocess
import sys
import threading
from contextlib import suppress
from pathlib import Path


def _environment():
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        # The system GI bindings need the distribution's GLib, not PyInstaller's.
        if "LD_LIBRARY_PATH_ORIG" in env:
            env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


class Backend:
    def __init__(self, handle, report):
        self.handle = handle
        self.report = report
        self._channel = self._process = self._reader = self._target = None

    def start(self):
        if self._channel is not None:
            return
        helper = Path(__file__).with_name("ibus_engine.py")
        local, remote = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self._channel = local
        try:
            with remote:
                self._process = subprocess.Popen(
                    ["/usr/bin/python3", "-I", str(helper), str(remote.fileno())],
                    pass_fds=(remote.fileno(),),
                    env=_environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            local.settimeout(4)
            message = local.recv(2048)
            if message != b"ready":
                raise RuntimeError(message.decode() or "无法切换到九键拼音，请检查 IBus 输入源。")
            local.settimeout(None)
            # An IBus client may be waiting synchronously for its own Qt key event.
            self._reader = threading.Thread(target=self._read, args=(local,), daemon=True)
            self._reader.start()
        except OSError as exc:
            self.stop()
            raise RuntimeError("无法启动 IBus，请检查系统 Python 3 和 IBus 会话。") from exc
        except RuntimeError:
            self.stop()
            raise

    def _read(self, channel):
        try:
            while self._channel is channel:
                packet = channel.recv(256)
                if not packet or self._channel is not channel:
                    break
                if packet == b"cancel":
                    self._target = None
                    self.handle("cancel")
                    continue
                self._target, key = packet.split(b" ", 1)
                channel.send(b"yes" if self.handle(key.decode()) else b"no")
        except Exception:  # noqa: BLE001
            # An error in the key handler must not leave an IBus client waiting.
            with suppress(OSError):
                channel.shutdown(socket.SHUT_RDWR)
        if self._channel is channel:
            self.report("IBus 已断开或已切换输入法，九键拼音已关闭。")

    def stop(self):
        channel, self._channel = self._channel, None
        if channel is not None:
            with suppress(OSError):
                channel.shutdown(socket.SHUT_RDWR)
            channel.close()
        if self._reader and self._reader is not threading.current_thread():
            self._reader.join(timeout=0.5)
        if self._process:
            try:
                self._process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        self._process = self._reader = self._target = None

    def _send(self, command):
        channel, target = self._channel, self._target
        if channel is not None and target is not None:
            try:
                channel.send(target + b" " + command)
            except OSError as exc:
                raise RuntimeError("无法通过 IBus 输入文字。") from exc

    def commit(self, text):
        if text:
            self._send(b"commit " + text.encode())

    def present(self, state):
        """Let the compositor place the preedit and candidates at the text cursor."""
        reading = state.selected.pinyin if state.selected else ""
        preedit = f"{state.digits}  {reading}".strip()
        choices = [candidate.text for candidate in state.visible]
        selection = state.index - state.page_start
        self._send(b"show " + json.dumps([preedit, choices, selection], ensure_ascii=False).encode())
        return True
