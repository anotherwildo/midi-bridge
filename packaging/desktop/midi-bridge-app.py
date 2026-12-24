"""Starts MIDI Bridge in the packaged macOS and Windows apps."""
import sys


def selftest() -> int:
    """`"MIDI Bridge" --selftest [log file]`: check that everything the app needs is in
    the package (the build runs this; it needs no MIDI gear or screen). A Windows
    app has no console, so what it finds can go in a file."""
    import faulthandler
    import os
    import tempfile
    log = open(sys.argv[2], "w", encoding="utf-8", buffering=1) if len(sys.argv) > 2 else sys.stdout
    if log:
        faulthandler.enable(log)

    def say(text):
        if log:
            print(text, file=log, flush=True)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()     # leave the real settings alone
    from PySide6.QtCore import qInstallMessageHandler
    from midibridge import __version__, gui, tutor
    from midibridge.demo import DemoEngine
    from midibridge.engine_portable import Engine
    from midibridge.model import PortRef, Processing, Route, Settings
    from midibridge.support import IMAGE
    qInstallMessageHandler(lambda _kind, _where, text: say(f"Qt: {text}"))
    app = gui.App([])
    icon = gui.app_icon().pixmap(64, 64)
    engine = Engine()
    say(f"MIDI ports: {[[p.ref.label for p in side] for side in engine.list_ports()]}")
    engine.close()
    demo = DemoEngine()
    keys, synth = demo.list_ports()[0][1].ref, demo.list_ports()[1][2].ref
    win = gui.MainWindow(demo, Settings(routes=[Route(keys, synth)]))
    win.show()
    app.processEvents()
    from midibridge._core import Processor
    checks = {"icon": not icon.isNull() and icon.toImage().pixelColor(32, 58).alpha() > 0,
              "support image": IMAGE.is_file(),
              "manual": bool(tutor.find_docs("midibridge", "midi-bridge")),
              "connection": win.table.item(0, 5).text() == "Connected",
              "routing core": Processor().process(b"\x90\x3c\x64", Processing(transpose=2))
              == b"\x90\x3e\x64" and PortRef("a", "b").label == "a – b"}
    win.quit()
    app.aboutToQuit.emit()           # waits for the tutor's check
    bad = [k for k, ok in checks.items() if not ok]
    say(f"Ouroboros MIDI Bridge {__version__}: " + (f"FAILED: {', '.join(bad)}" if bad else "all good"))
    return 1 if bad else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    from midibridge.gui import main
    sys.exit(main())
