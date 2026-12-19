"""ALSA sequencer engine.

* Direct routes are plain ALSA subscriptions (source -> destination), routed by
  the kernel with no added latency – the same thing `aconnect` does.
* Processed routes go through this app: source -> our "in" port -> transform
  -> our "out" port -> destination.
* A monitor port listens to every active source so the GUI can show activity.

Works the same under PipeWire (Fedora's default), which exposes MIDI through
the ALSA sequencer.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass

from alsa_midi import (ALSAError, ControlChangeEvent, MidiBytesEvent, PortCaps,
                       PortType, SequencerClient)

from .model import APP_NAME, PortRef, Route
from .transform import Processor, process

IN_CAPS = PortCaps.WRITE | PortCaps.SUBS_WRITE
OUT_CAPS = PortCaps.READ | PortCaps.SUBS_READ
HIDDEN = PortCaps.NO_EXPORT
APP_TYPE = PortType.MIDI_GENERIC | PortType.APPLICATION


@dataclass(frozen=True)
class PortInfo:
    client_id: int
    port_id: int
    client: str
    port: str

    @property
    def addr(self) -> tuple[int, int]:
        return (self.client_id, self.port_id)

    @property
    def ref(self) -> PortRef:
        return PortRef(self.client, self.port)


class _Processed:
    """ALSA ports and state for one processed route."""

    def __init__(self, route: Route, inp, out):
        self.route = route
        self.inp = inp
        self.out = out
        self.proc = Processor()
        self.src_addr: tuple[int, int] | None = None
        self.dst_addr: tuple[int, int] | None = None


class Engine:
    def __init__(self):
        self.client = SequencerClient(APP_NAME)
        self._lock = threading.RLock()
        self.monitor = self.client.create_port(
            "monitor", IN_CAPS | HIDDEN, APP_TYPE)
        self.control_out = self.client.create_port(
            "control", OUT_CAPS | HIDDEN, APP_TYPE)
        self._direct: dict[str, tuple[tuple, tuple]] = {}   # route id -> (src, dst)
        self._processed: dict[str, _Processed] = {}
        self._by_inport: dict[int, _Processed] = {}
        self._monitored: set[tuple[int, int]] = set()
        self.activity: dict[tuple[int, int], int] = {}      # source addr -> count
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # ------------------------------------------------------------ ports
    def list_ports(self) -> tuple[list[PortInfo], list[PortInfo]]:
        """Return (sources, destinations), excluding this app's own ports."""
        sources, dests = [], []
        with self._lock:
            ports = self.client.list_ports(include_midi_through=True)
        for p in ports:
            if p.client_id == self.client.client_id:
                continue
            info = PortInfo(p.client_id, p.port_id, p.client_name, p.name)
            caps = p.capability
            if caps & PortCaps.READ and caps & PortCaps.SUBS_READ:
                sources.append(info)
            if caps & PortCaps.WRITE and caps & PortCaps.SUBS_WRITE:
                dests.append(info)
        return sources, dests

    # ----------------------------------------------------------- routes
    def apply(self, route: Route, src: PortInfo | None, dst: PortInfo | None) -> str:
        """Make the ALSA state match `route`. Returns a status string:
        'live', 'waiting' (a device is missing), 'off' or 'error: ...'."""
        if not route.enabled:
            self.remove(route.id)
            return "off"
        if src is None or dst is None:
            # Device unplugged: ALSA already dropped its subscriptions.
            self._direct.pop(route.id, None)
            pr = self._processed.get(route.id)
            if pr:
                pr.src_addr = pr.dst_addr = None
            return "waiting"
        try:
            with self._lock:
                if route.mode == "direct":
                    self._drop_processed(route.id)
                    want = (src.addr, dst.addr)
                    have = self._direct.get(route.id)
                    if have and have != want:
                        self._unsub(*have)
                    # Also re-checks each poll, so a connection removed by
                    # another tool (or a quick re-plug) comes back.
                    if not self._is_subscribed(*want):
                        self.client.subscribe_port(*want)
                    self._direct[route.id] = want
                else:
                    self._drop_direct(route.id)
                    pr = self._ensure_processed(route)
                    pr.route = route
                    me_in = (self.client.client_id, pr.inp.port_id)
                    me_out = (self.client.client_id, pr.out.port_id)
                    if pr.src_addr and pr.src_addr != src.addr:
                        self._unsub(pr.src_addr, me_in)
                    if not self._is_subscribed(src.addr, me_in):
                        pr.inp.connect_from(src.addr)
                    pr.src_addr = src.addr
                    if pr.dst_addr and pr.dst_addr != dst.addr:
                        self._unsub(me_out, pr.dst_addr)
                    if not self._is_subscribed(me_out, dst.addr):
                        pr.out.connect_to(dst.addr)
                    pr.dst_addr = dst.addr
            self._watch(src.addr)
            return "live"
        except ALSAError as e:
            return f"error: {e}"

    def remove(self, route_id: str) -> None:
        with self._lock:
            self._drop_direct(route_id)
            self._drop_processed(route_id)

    def sync_monitors(self, active_sources: set[tuple[int, int]]) -> None:
        """Stop monitoring sources no longer used by any live route."""
        with self._lock:
            for addr in list(self._monitored - active_sources):
                self._unsub(addr, (self.client.client_id, self.monitor.port_id))
                self._monitored.discard(addr)

    def panic(self) -> None:
        """All Notes Off + Reset All Controllers on all 16 channels of every
        destination, and forget held notes."""
        dests = {d for _, d in self._direct.values()}
        with self._lock:
            for pr in self._processed.values():
                pr.proc.clear()
                if pr.dst_addr:
                    dests.add(pr.dst_addr)
            for d in dests:
                for ch in range(16):
                    for cc in (123, 121, 120):
                        self.client.event_output(
                            ControlChangeEvent(channel=ch, param=cc, value=0),
                            port=self.control_out, dest=d)
            self.client.drain_output()

    def close(self) -> None:
        self._running = False
        self._thread.join(timeout=1)
        with self._lock:
            for rid in list(self._direct):
                self._drop_direct(rid)
            for rid in list(self._processed):
                self._drop_processed(rid)
            self.client.close()

    # ---------------------------------------------------------- helpers
    def _is_subscribed(self, src, dst) -> bool:
        try:
            subs = self.client.list_port_subscribers(src)
        except ALSAError:
            return False
        dst = tuple(dst)
        return any((s.addr.client_id, s.addr.port_id) == dst for s in subs)

    def _unsub(self, src, dst) -> None:
        try:
            self.client.unsubscribe_port(src, dst)
        except ALSAError:
            pass

    def _drop_direct(self, rid: str) -> None:
        pair = self._direct.pop(rid, None)
        if pair:
            self._unsub(*pair)

    def _ensure_processed(self, route: Route) -> _Processed:
        pr = self._processed.get(route.id)
        if pr is None:
            name = f"route {route.id}"
            inp = self.client.create_port(f"{name} in", IN_CAPS, APP_TYPE)
            out = self.client.create_port(f"{name} out", OUT_CAPS, APP_TYPE)
            pr = _Processed(route, inp, out)
            self._processed[route.id] = pr
            self._by_inport[inp.port_id] = pr
        return pr

    def _drop_processed(self, rid: str) -> None:
        pr = self._processed.pop(rid, None)
        if pr:
            self._by_inport.pop(pr.inp.port_id, None)
            for port in (pr.inp, pr.out):
                try:
                    port.close()
                except ALSAError:
                    pass

    def _watch(self, src) -> None:
        mon = (self.client.client_id, self.monitor.port_id)
        if src in self._monitored and self._is_subscribed(src, mon):
            return
        try:
            with self._lock:
                self.monitor.connect_from(src)
            self._monitored.add(src)
        except ALSAError:
            pass

    # ------------------------------------------------------------- loop
    def _loop(self) -> None:
        while self._running:
            try:
                # raw MIDI bytes, for midi-bridge-core
                ev = self.client.event_input(prefer_bytes=True, timeout=0.1)
            except ALSAError:
                continue
            if ev is None or ev.dest is None:
                continue
            port_id = ev.dest.port_id
            if port_id == self.monitor.port_id:
                if ev.source is not None:
                    a = (ev.source.client_id, ev.source.port_id)
                    self.activity[a] = self.activity.get(a, 0) + 1
                continue
            pr = self._by_inport.get(port_id)
            if pr is None or not isinstance(ev, MidiBytesEvent):
                continue
            out = process(ev, pr.route.processing, pr.proc)
            if out is None:
                continue
            with self._lock:
                try:
                    self.client.event_output(out, port=pr.out)
                    self.client.drain_output()
                except ALSAError:
                    pass
