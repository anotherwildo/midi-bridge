"""The macOS and Windows engine, against a stand-in for RtMidi (no MIDI hardware
needed), and what each system does its own way."""
import sys
import types

import pytest

from midibridge.model import PortRef, Processing, Route, Settings


class FakeError(Exception):
    pass


@pytest.fixture
def rt(monkeypatch):
    mod = types.SimpleNamespace(ins=[], outs=[], made=[], busy=set(), RtMidiError=FakeError)

    class Port:
        def __init__(self, name=""):
            self.opened, self.sent, self.deleted, self.cb = None, [], False, None
            mod.made.append(self)

        def get_ports(self):
            return list(mod.ins if isinstance(self, In) else mod.outs)

        def open_port(self, i, name):
            raw = self.get_ports()[i]
            if raw in mod.busy:
                raise FakeError("busy")
            assert not any(p.opened == raw and type(p) is type(self) and not p.deleted
                           for p in mod.made), "opened twice"
            self.opened = raw

        def open_virtual_port(self, name):
            self.opened = name

        def send_message(self, m):
            self.sent.append(m)

        def close_port(self):
            pass

        def delete(self):
            self.deleted = True

    class In(Port):
        def ignore_types(self, **kw):
            assert not any(kw.values())

        def set_callback(self, cb):
            self.cb = lambda msg: cb((msg, 0.0), None)

    class Out(Port):
        pass

    mod.MidiIn, mod.MidiOut = In, Out
    mod.open = lambda cls: {p.opened: p for p in mod.made
                            if type(p) is cls and p.opened and not p.deleted}
    monkeypatch.setitem(sys.modules, "rtmidi", mod)
    return mod


class Rig:
    """An engine with its routes, polled the way the window does it."""

    def __init__(self, **kw):
        from midibridge.engine_portable import Engine
        self.engine, self.routes = Engine(**kw), []

    def add(self, src, dst, **kw):
        self.routes.append(Route(PortRef(src, src), PortRef(dst, dst), **kw))
        return self.routes[-1]

    def poll(self):
        ins, outs = self.engine.list_ports()
        find = lambda ports, ref: next((p for p in ports if p.ref.key == ref.key), None)
        return [self.engine.apply(r, find(ins, r.source), find(outs, r.dest)) for r in self.routes]


def test_routes_share_devices_and_process(rt):
    rt.ins, rt.outs = ["Keys"], ["Synth", "Drums"]
    rig = Rig(virtual=False, windows=False)
    rig.add("Keys", "Synth")
    up = rig.add("Keys", "Drums", mode="processed", processing=Processing(transpose=12))
    rig.add("Keys", "Synth", mode="processed", processing=Processing(pass_notes=False))
    assert rig.poll() == ["live"] * 3 == rig.poll()
    keys, outs = rt.open(rt.MidiIn)["Keys"], rt.open(rt.MidiOut)
    keys.cb([0x90, 60, 100])
    assert outs["Synth"].sent == [[0x90, 60, 100]] and outs["Drums"].sent == [[0x90, 72, 100]]
    # the note-off matches, even though the setting changed while the key was down
    up.processing.transpose = 0
    rig.poll()
    keys.cb([0x80, 60, 0])
    assert outs["Drums"].sent[-1] == [0x80, 72, 0]
    keys.cb([0xF0, 1, 2, 0xF7])
    assert outs["Synth"].sent[-2:] == [[0xF0, 1, 2, 0xF7]] * 2
    assert list(rig.engine.activity.values()) == [3]
    rig.engine.panic()
    assert outs["Drums"].sent[-1] == [0xBF, 120, 0]
    # a route that's turned off lets go of what only it used
    up.enabled = False
    assert rig.poll()[1] == "off"
    assert set(rt.open(rt.MidiOut)) == {"Synth"} and not keys.deleted
    rig.engine.close()
    assert not rt.open(rt.MidiIn) and not rt.open(rt.MidiOut)


def test_unplugging_and_plugging_in_again(rt):
    rt.ins, rt.outs = ["Keys"], ["Synth"]
    rig = Rig(virtual=False, windows=False)
    rig.add("Keys", "Synth")
    rig.poll()
    old = rt.open(rt.MidiIn)["Keys"]
    rt.ins = []
    assert rig.poll() == ["waiting"] and old.deleted and not rt.open(rt.MidiOut)
    rt.ins = ["Keys"]
    assert rig.poll() == ["live"]
    rt.open(rt.MidiIn)["Keys"].cb([0xF8])
    assert rt.open(rt.MidiOut)["Synth"].sent == [[0xF8]]


def test_windows_port_numbers_can_change(rt):
    rt.ins, rt.outs = ["Pad 0", "Keys 1", "Keys 2"], ["Microsoft GS Wavetable Synth 0", "Synth 1"]
    rig = Rig(windows=True)
    assert [p.port for p in rig.engine.list_ports()[0]] == ["Pad", "Keys", "Keys (2)"]
    rig.add("Keys", "Synth")
    rig.add("Keys (2)", "Synth")
    assert rig.poll() == ["live", "live"]
    assert set(rt.open(rt.MidiIn)) == {"Keys 1", "Keys 2"}
    rt.ins, rt.outs = ["Keys 0", "Keys 1"], ["Synth 0"]
    assert rig.poll() == ["live", "live"]


def test_a_port_another_program_has(rt):
    rt.ins, rt.outs, rt.busy = ["Keys 0"], ["Synth 0"], {"Keys 0"}
    rig = Rig(windows=True)
    rig.add("Keys", "Synth")
    assert rig.poll() == ["error: another program is using it"]
    assert not rt.open(rt.MidiOut)
    rt.busy = set()
    assert rig.poll() == ["live"]


def test_mac_has_ports_for_other_apps(rt):
    from midibridge.engine_portable import OTHER_APPS
    rt.ins, rt.outs = ["Keys", "MIDI Bridge"], ["MIDI Bridge", "Synth"]
    rig = Rig(virtual=True, windows=False)
    ins, outs = rig.engine.list_ports()
    assert [p.ref.label for p in ins] == ["Other apps – MIDI Bridge", "Keys"]
    assert [p.port for p in outs] == ["MIDI Bridge", "Synth"]
    rig.routes = [Route(PortRef("Keys", "Keys"), OTHER_APPS.ref),
                  Route(OTHER_APPS.ref, PortRef("Synth", "Synth"))]
    assert rig.poll() == ["live", "live"]
    rt.open(rt.MidiIn)["Keys"].cb([0x90, 1, 1])
    assert rt.open(rt.MidiOut)["MIDI Bridge"].sent == [[0x90, 1, 1]]
    rt.open(rt.MidiIn)["MIDI Bridge"].cb([0x90, 2, 2])
    assert rt.open(rt.MidiOut)["Synth"].sent == [[0x90, 2, 2]]
    for r in rig.routes:
        rig.engine.remove(r.id)
    assert set(rt.open(rt.MidiIn)) == set(rt.open(rt.MidiOut)) == {"MIDI Bridge"}
    rig.engine.close()
    assert not rt.open(rt.MidiIn) and not rt.open(rt.MidiOut)


def test_settings_keep_names_with_accents(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    s = Settings(routes=[Route(PortRef("Clavier é", "Clavier é"), PortRef("Синт", "Синт"))])
    s.save()
    assert Settings.load().routes == s.routes


@pytest.mark.skipif(sys.platform == "win32", reason="this is the Mac's way")
def test_start_at_login_on_a_mac(tmp_path, monkeypatch):
    import plistlib
    from midibridge import autostart
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(autostart.Path, "home", classmethod(lambda c: tmp_path))
    assert not autostart.enabled()
    autostart.set_enabled(True)
    assert autostart.enabled()
    agent = plistlib.loads(next((tmp_path / "Library/LaunchAgents").iterdir()).read_bytes())
    assert agent["ProgramArguments"][-1] == "--hidden" and agent["RunAtLoad"]
    autostart.set_enabled(False)
    assert not autostart.enabled()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_start_at_login_on_windows(monkeypatch):
    from midibridge import autostart
    monkeypatch.setattr(autostart, "APP_NAME", "MIDI Bridge test")
    assert not autostart.enabled()
    autostart.set_enabled(True)
    assert autostart.enabled()
    autostart.set_enabled(False)
    autostart.set_enabled(False)
    assert not autostart.enabled()


def test_closing_hides_but_quitting_quits(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    from midibridge import gui
    from midibridge.demo import DemoEngine
    app = QApplication.instance() or QApplication([])
    win = gui.MainWindow(DemoEngine(), Settings())
    win.tray = types.SimpleNamespace(showMessage=lambda *a: None)
    win.show()
    win.close()
    assert not win.isVisible() and not win._quitting
    monkeypatch.setattr(gui.QApplication, "quit", staticmethod(lambda: None))
    win.quit()
    assert win._quitting
    app.aboutToQuit.emit()
