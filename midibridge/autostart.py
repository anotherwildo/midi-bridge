"""Start at login: a .desktop file on Linux, a launch agent on macOS, the
registry's Run key on Windows."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .model import APP_ID, APP_NAME

MAC_ID = "net.williammaitland.midi-bridge"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _file() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{MAC_ID}.plist"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") \
        / "autostart" / f"{APP_ID}.desktop"


def _command() -> list[str]:
    if getattr(sys, "frozen", False):           # the packaged app
        return [sys.executable, "--hidden"]
    return [sys.executable, "-m", "midibridge", "--hidden"]


def enabled() -> bool:
    if sys.platform != "win32":
        return _file().exists()
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, APP_NAME)[0])
    except OSError:
        return False


def set_enabled(on: bool) -> None:
    if sys.platform == "win32":
        import subprocess
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if on:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ,
                                  subprocess.list2cmdline(_command()))
            elif enabled():
                winreg.DeleteValue(key, APP_NAME)
        return
    path = _file()
    if not on:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        import plistlib
        path.write_bytes(plistlib.dumps({"Label": MAC_ID, "ProgramArguments": _command(),
                                         "RunAtLoad": True, "ProcessType": "Interactive"}))
    else:
        path.write_text(
            "[Desktop Entry]\nType=Application\n"
            f"Name={APP_NAME}\nExec={APP_ID} --hidden\nIcon={APP_ID}\n"
            "X-GNOME-Autostart-enabled=true\n")
