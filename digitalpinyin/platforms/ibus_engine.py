"""Temporary IBus component. Run by ibus.py with the distribution's Python and GI."""

import json
import os
import socket
import sys


def run(channel):
    try:
        import gi

        gi.require_version("IBus", "1.0")
        from gi.repository import GLib, IBus
    except (ImportError, ValueError):
        channel.send("请安装 IBus 的 Python 绑定（python3-gi 和 gir1.2-ibus-1.0）。".encode())
        return

    IBus.init()
    bus = IBus.Bus()
    if not bus.is_connected():
        channel.send("Wayland 需要正在运行的 IBus，请在桌面设置中启用 IBus。".encode())
        return
    previous = bus.get_global_engine()
    if not previous or not previous.get_name() or previous.get_name().startswith("digitalpinyin-"):
        channel.send("请先在桌面中选择一个常规 IBus 输入源。".encode())
        return

    loop = GLib.MainLoop()
    name = f"digitalpinyin-{os.getpid()}"
    ready = False
    target = None
    generation = 0
    keys = {
        **{IBus.KEY_KP_0 + i: str(i) for i in range(10)},
        IBus.KEY_KP_Add: "plus",
        IBus.KEY_KP_Subtract: "minus",
        IBus.KEY_KP_Multiply: "multiply",
        IBus.KEY_KP_Divide: "divide",
        IBus.KEY_KP_Enter: "enter",
        IBus.KEY_KP_Decimal: "decimal",
        IBus.KEY_KP_Separator: "decimal",
        IBus.KEY_space: "space",
        IBus.KEY_BackSpace: "backspace",
        IBus.KEY_Escape: "escape",
    }
    mod = IBus.ModifierType
    modified = (
        mod.SHIFT_MASK
        | mod.CONTROL_MASK
        | mod.MOD1_MASK
        | mod.MOD4_MASK
        | mod.MOD5_MASK
        | mod.SUPER_MASK
        | mod.META_MASK
        | mod.HYPER_MASK
    )

    def show(preedit="", choices=(), selection=0):
        text = IBus.Text.new_from_string
        target.update_preedit_text(text(preedit), len(preedit), bool(preedit))
        if choices:
            table = IBus.LookupTable.new(len(choices), 0, True, False)
            for choice in choices:
                table.append_candidate(text(choice))
            table.set_cursor_pos(selection)
            target.update_lookup_table(table, True)
        else:
            target.hide_lookup_table()

    def cancel():
        nonlocal target, generation
        if target is not None:
            show()
            target = None
            generation += 1
            try:
                channel.send(b"cancel")
            except OSError:
                loop.quit()

    def receive(*_):
        # Commands are separate packets. A focus change invalidates any queued text.
        try:
            packet = channel.recv(16384)
            if not packet:
                loop.quit()
                return False
            if packet in (b"yes", b"no"):
                return packet
            token, action, payload = packet.split(b" ", 2)
            if target is not None and int(token) == generation:
                if action == b"show":
                    show(*json.loads(payload))
                elif action == b"commit":
                    show()
                    target.commit_text(IBus.Text.new_from_string(payload.decode()))
            return True
        except (OSError, ValueError):
            loop.quit()
            return False

    class Engine(IBus.Engine):
        private = False

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.held = set()

        def do_set_content_type(self, purpose, hints):
            self.private = purpose in (IBus.InputPurpose.PASSWORD, IBus.InputPurpose.PIN) or bool(
                hints & getattr(IBus.InputHints, "PRIVATE", 0)
            )
            if self.private:
                self.held.clear()
                cancel()

        def do_reset(self):
            if target is self:
                cancel()

        def do_focus_out(self):
            self.held.clear()
            self.do_reset()

        def do_disable(self):
            self.do_focus_out()

        def do_process_key_event(self, value, code, state):
            nonlocal target
            if not ready or self.private:
                return False
            physical = code or -value
            if state & mod.RELEASE_MASK:
                if physical not in self.held:
                    return False
                self.held.discard(physical)
                return True
            if physical in self.held:
                return True
            key = keys.get(value)
            if not key or state & modified:
                cancel()
                return False
            if target is not self:
                cancel()
                target = self
            try:
                channel.send(f"{generation} {key}".encode())
            except OSError:
                loop.quit()
                return False
            # During the synchronous decision, accept any earlier queued commits.
            reply = receive()
            while reply is True:
                reply = receive()
            if reply == b"yes":
                self.held.add(physical)
                return True
            return False

    factory = IBus.Factory.new(bus.get_connection())
    factory.add_engine(name, Engine.__gtype__)
    component = IBus.Component.new(
        f"org.freedesktop.IBus.DigitalPinyin.p{os.getpid()}", "DigitalPinyin", "1", "", "", "", "", ""
    )
    component.add_engine(IBus.EngineDesc.new(name, "数字拼音", "九键拼音", "zh", "", "", "", "default"))
    if not bus.register_component(component):
        channel.send("无法在当前会话中注册 IBus 输入法。".encode())
        return

    def activated(bus, result):
        nonlocal ready
        try:
            ready = bus.set_global_engine_async_finish(result)
            if ready:
                channel.send(b"ready")
                return
        except (GLib.Error, OSError):
            pass
        loop.quit()

    def switched(_, selected):
        if ready and selected != name:
            loop.quit()

    bus.set_watch_ibus_signal(True)
    bus.connect("global-engine-changed", switched)
    bus.connect("disconnected", lambda *_: loop.quit())
    channel.settimeout(0.6)
    GLib.io_add_watch(channel.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, receive)
    # The engine factory needs this same GLib loop to service CreateEngine.
    bus.set_global_engine_async(name, 3000, None, activated)
    try:
        loop.run()
    finally:
        # Respect an explicit switch made by the user during the session.
        current = bus.get_global_engine() if bus.is_connected() else None
        if current:
            wanted = previous.get_name() if current.get_name() == name else current.get_name()
            # IBus re-evaluates the global engine when a dynamic component disappears.
            # Detach first so a successful restoration isn't immediately undone.
            bus.get_connection().close_sync(None)
            bus.destroy()
            session = IBus.Bus()
            if session.is_connected():
                active = session.get_global_engine()
                if not active or active.get_name() != wanted:
                    session.set_global_engine(wanted)


if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as connection:
        run(connection)
