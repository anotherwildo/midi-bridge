# PyInstaller spec for macOS (MIDI Bridge.app) and Windows (MIDI Bridge\MIDI Bridge.exe).
# Built by .github/workflows/desktop.yml:  pyinstaller packaging/desktop/midi-bridge.spec
import os
import re
import sys

root = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
version = re.search(r'^version = "([^"]+)"', open(os.path.join(root, "pyproject.toml"),
                                                  encoding="utf-8").read(), re.M).group(1)
mac = sys.platform == "darwin"
icon = os.path.join(root, "build", "midi-bridge.icns" if mac else "midi-bridge.ico")

a = Analysis(
    [os.path.join(SPECPATH, "midi-bridge-app.py")],
    pathex=[root],              # `maturin develop` puts the Rust core in midibridge/ first
    datas=[(os.path.join(root, "midibridge", d), "midibridge/" + d)
           for d in ("icons", "support")]
    # the tutor's manual (midibridge/help has a link to it, which Windows can't follow)
    + [(os.path.join(root, "README.md"), "midibridge/help")],
    # PySide6.QtSvg: Qt needs it to show the SVG icon
    hiddenimports=["rtmidi", "PySide6.QtSvg", "midibridge._core", "midibridge.engine_portable"],
    excludes=["tkinter", "alsa_midi", "PIL", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Ouroboros MIDI Bridge", console=False,
          icon=icon if os.path.exists(icon) else None)
coll = COLLECT(exe, a.binaries, a.datas, name="Ouroboros MIDI Bridge")
if mac:
    app = BUNDLE(
        coll,
        name="Ouroboros MIDI Bridge.app",
        icon=icon if os.path.exists(icon) else None,
        bundle_identifier="net.williammaitland.midi-bridge",
        version=version,
        info_plist={
            "CFBundleName": "Ouroboros MIDI Bridge",
            "CFBundleDisplayName": "Ouroboros MIDI Bridge",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.music",
        },
    )
