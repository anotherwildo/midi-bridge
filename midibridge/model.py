"""Route definitions and settings persistence."""
from __future__ import annotations

import json
import os
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "Ouroboros MIDI Bridge"
# what other programs see as its MIDI name; saved connections depend on it
MIDI_NAME = "MIDI Bridge"
APP_ID = "midi-bridge"


def config_dir() -> Path:
    if os.environ.get("XDG_CONFIG_HOME"):
        base = Path(os.environ["XDG_CONFIG_HOME"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path.home() / ".config"
    path = base / APP_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass
class PortRef:
    """A port identified by names, so routes survive reboots and re-plugging
    (ALSA client numbers change; names normally don't)."""
    client: str
    port: str

    @property
    def key(self) -> str:
        return f"{self.client}::{self.port}"

    @property
    def label(self) -> str:
        if self.port.startswith(self.client):
            return self.port
        return f"{self.client} – {self.port}"


@dataclass(frozen=True)
class PortInfo:
    """A port that's there now, as the engines list it."""
    client_id: int | str       # with port_id, the engine's own address for the port
    port_id: int | str
    client: str
    port: str
    about: str = ""            # for the tooltip

    @property
    def addr(self) -> tuple:
        return (self.client_id, self.port_id)

    @property
    def ref(self) -> PortRef:
        return PortRef(self.client, self.port)

    @property
    def tip(self) -> str:
        return self.about or f"{self.client}  (ALSA {self.client_id}:{self.port_id})"


@dataclass
class Processing:
    in_channel: int = 0        # 0 = any, 1-16 = only this channel
    out_channel: int = 0       # 0 = keep, 1-16 = force this channel
    transpose: int = 0         # semitones, -48..48
    velocity_scale: int = 100  # percent, 10..200
    fixed_velocity: int = 0    # 0 = off, 1-127 = every note-on uses this
    pass_notes: bool = True
    pass_cc: bool = True
    pass_pitchbend: bool = True
    pass_program: bool = True
    pass_aftertouch: bool = True
    pass_clock: bool = True    # clock / start / stop / continue / song position
    pass_sysex: bool = True

    def is_default(self) -> bool:
        return self == Processing()


@dataclass
class Route:
    source: PortRef
    dest: PortRef
    mode: str = "direct"       # "direct" (passed on unchanged) or "processed"
    enabled: bool = True
    processing: Processing = field(default_factory=Processing)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    @classmethod
    def from_dict(cls, d: dict) -> "Route":
        return cls(
            source=PortRef(**d["source"]),
            dest=PortRef(**d["dest"]),
            mode=d.get("mode", "direct"),
            enabled=d.get("enabled", True),
            processing=Processing(**d.get("processing", {})),
            id=d.get("id") or uuid.uuid4().hex[:8],
        )


@dataclass
class Settings:
    routes: list[Route] = field(default_factory=list)
    minimize_to_tray: bool = True
    start_hidden: bool = False
    theme: str = "dark"        # "dark", "light" or "system"

    @property
    def path(self) -> Path:
        return config_dir() / "routes.json"

    def save(self) -> None:
        data = {
            "version": 1,
            "minimize_to_tray": self.minimize_to_tray,
            "start_hidden": self.start_hidden,
            "theme": self.theme,
            "routes": [asdict(r) for r in self.routes],
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        try:
            data = json.loads(s.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return s
        s.minimize_to_tray = data.get("minimize_to_tray", True)
        s.start_hidden = data.get("start_hidden", False)
        s.theme = data.get("theme", "dark")
        for rd in data.get("routes", []):
            try:
                s.routes.append(Route.from_dict(rd))
            except (KeyError, TypeError):
                continue
        return s
