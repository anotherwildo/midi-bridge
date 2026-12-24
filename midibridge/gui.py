"""Qt (PySide6) user interface – looks native under KDE Plasma."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import (QAction, QActionGroup, QColor, QIcon, QPainter,
                           QPalette, QPixmap)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox,
                               QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSpinBox,
                               QSplitter, QSystemTrayIcon, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import autostart
from .model import APP_ID, APP_NAME, PortRef, Processing, Route, Settings
from .support import add_support_actions
from .tutor import add_tutor_action

HERE = Path(__file__).resolve().parent
ICON_PATH = HERE / "icons" / "midi-bridge.svg"
LINUX = sys.platform.startswith("linux")
MAC = sys.platform == "darwin"


def app_icon() -> QIcon:
    if ICON_PATH.exists():
        return QIcon(str(ICON_PATH))
    return QIcon.fromTheme("audio-midi", QIcon.fromTheme("audio-card"))


def led(color: str) -> QIcon:
    pm = QPixmap(14, 14)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(QColor(color).darker(150))
    p.drawEllipse(1, 1, 12, 12)
    p.end()
    return QIcon(pm)


_SYSTEM_LOOK: dict = {}


def apply_theme(app: QApplication, theme: str) -> None:
    """Switch between a dark theme, a light theme and the desktop's own
    look (e.g. whatever Breeze colour scheme KDE is using)."""
    if not _SYSTEM_LOOK:
        _SYSTEM_LOOK["style"] = app.style().name()
        _SYSTEM_LOOK["palette"] = QPalette(app.palette())
    if theme == "system":
        app.setStyle(_SYSTEM_LOOK["style"])
        app.setPalette(_SYSTEM_LOOK["palette"])
        return
    app.setStyle("Fusion")
    pal = QPalette()
    if theme == "dark":
        c = {
            QPalette.Window: "#232629", QPalette.WindowText: "#eff0f1",
            QPalette.Base: "#1b1e20", QPalette.AlternateBase: "#26292c",
            QPalette.Text: "#eff0f1", QPalette.Button: "#31363b",
            QPalette.ButtonText: "#eff0f1", QPalette.BrightText: "#ffffff",
            QPalette.Highlight: "#3daee9", QPalette.HighlightedText: "#ffffff",
            QPalette.ToolTipBase: "#31363b", QPalette.ToolTipText: "#eff0f1",
            QPalette.PlaceholderText: "#7f8c8d", QPalette.Link: "#3daee9",
            QPalette.Mid: "#3b4045", QPalette.Dark: "#141618",
            QPalette.Shadow: "#0a0b0c", QPalette.Light: "#4d5359",
        }
        for role, color in c.items():
            pal.setColor(role, QColor(color))
        for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
            pal.setColor(QPalette.Disabled, role, QColor("#6e7378"))
        pal.setColor(QPalette.Disabled, QPalette.Button, QColor("#2a2e32"))
    else:
        pal = app.style().standardPalette()
        pal.setColor(QPalette.Highlight, QColor("#3daee9"))
    app.setPalette(pal)


# --------------------------------------------------------------------------
class RouteDialog(QDialog):
    """Edit how one route behaves."""

    def __init__(self, route: Route, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Route settings")
        self.route = route
        p = route.processing

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>{route.source.label}</b> → <b>{route.dest.label}</b>"))

        self.mode = QComboBox()
        self.mode.addItem("Direct – lowest latency, passes everything", "direct")
        self.mode.addItem("Processed – filter, remap channel, transpose…", "processed")
        self.mode.setCurrentIndex(0 if route.mode == "direct" else 1)
        form0 = QFormLayout()
        form0.addRow("Mode:", self.mode)
        lay.addLayout(form0)

        self.proc_box = QGroupBox("Processing")
        form = QFormLayout(self.proc_box)
        self.in_ch = self._channel_combo("Any channel", p.in_channel)
        self.out_ch = self._channel_combo("Keep original", p.out_channel)
        self.transpose = QSpinBox()
        self.transpose.setRange(-48, 48)
        self.transpose.setSuffix(" semitones")
        self.transpose.setValue(p.transpose)
        self.vel_scale = QSpinBox()
        self.vel_scale.setRange(10, 200)
        self.vel_scale.setSuffix(" %")
        self.vel_scale.setValue(p.velocity_scale)
        self.fixed_vel = QSpinBox()
        self.fixed_vel.setRange(0, 127)
        self.fixed_vel.setSpecialValueText("Off")
        self.fixed_vel.setValue(p.fixed_velocity)
        form.addRow("Listen on:", self.in_ch)
        form.addRow("Send on:", self.out_ch)
        form.addRow("Transpose:", self.transpose)
        form.addRow("Velocity scale:", self.vel_scale)
        form.addRow("Fixed velocity:", self.fixed_vel)

        self.checks = {}
        grid = QHBoxLayout()
        col1, col2 = QVBoxLayout(), QVBoxLayout()
        items = [("pass_notes", "Notes"), ("pass_cc", "Control change"),
                 ("pass_pitchbend", "Pitch bend"), ("pass_program", "Program change"),
                 ("pass_aftertouch", "Aftertouch"), ("pass_clock", "Clock / transport"),
                 ("pass_sysex", "SysEx")]
        for i, (attr, text) in enumerate(items):
            cb = QCheckBox(text)
            cb.setChecked(getattr(p, attr))
            self.checks[attr] = cb
            (col1 if i < 4 else col2).addWidget(cb)
        col2.addStretch()
        grid.addLayout(col1)
        grid.addLayout(col2)
        form.addRow("Let through:", grid)
        lay.addWidget(self.proc_box)

        reset = QPushButton("Reset processing")
        reset.clicked.connect(self._reset)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.addButton(reset, QDialogButtonBox.ResetRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

        self.mode.currentIndexChanged.connect(self._sync)
        self._sync()

    @staticmethod
    def _channel_combo(zero_text: str, value: int) -> QComboBox:
        c = QComboBox()
        c.addItem(zero_text, 0)
        for ch in range(1, 17):
            c.addItem(f"Channel {ch}", ch)
        c.setCurrentIndex(value)
        return c

    def _sync(self):
        self.proc_box.setEnabled(self.mode.currentData() == "processed")

    def _reset(self):
        d = Processing()
        self.in_ch.setCurrentIndex(d.in_channel)
        self.out_ch.setCurrentIndex(d.out_channel)
        self.transpose.setValue(d.transpose)
        self.vel_scale.setValue(d.velocity_scale)
        self.fixed_vel.setValue(d.fixed_velocity)
        for attr, cb in self.checks.items():
            cb.setChecked(getattr(d, attr))

    def result_route(self) -> Route:
        p = Processing(
            in_channel=self.in_ch.currentData(),
            out_channel=self.out_ch.currentData(),
            transpose=self.transpose.value(),
            velocity_scale=self.vel_scale.value(),
            fixed_velocity=self.fixed_vel.value(),
            **{a: cb.isChecked() for a, cb in self.checks.items()},
        )
        return Route(source=self.route.source, dest=self.route.dest,
                     mode=self.mode.currentData(), enabled=self.route.enabled,
                     processing=p, id=self.route.id)


# --------------------------------------------------------------------------
class MainWindow(QMainWindow):
    COLS = ["On", "", "From", "To", "Mode", "Status"]

    def __init__(self, engine, settings: Settings):
        super().__init__()
        self.engine = engine
        self.settings = settings
        self.sources, self.dests = [], []
        self.status: dict[str, str] = {}
        self.route_src: dict[str, tuple[int, int] | None] = {}
        self._last_activity: dict = {}
        self._lit: dict[str, int] = {}
        self._quitting = False
        self.led_off, self.led_on = led("#5a6068"), led("#3ddc84")

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(820, 560)
        self._build_ui()
        self._build_menu()
        self._build_tray()

        self.refresh(force=True)
        self.poll = QTimer(self, interval=1500, timeout=self.refresh)
        self.poll.start()
        self.blink = QTimer(self, interval=60, timeout=self._update_activity)
        self.blink.start()

    # ------------------------------------------------------------- UI
    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)

        ports = QWidget()
        pl = QHBoxLayout(ports)
        pl.setContentsMargins(0, 0, 0, 0)
        self.src_list = QListWidget()
        self.dst_list = QListWidget()
        for lst in (self.src_list, self.dst_list):
            lst.setAlternatingRowColors(True)
        src_box = self._titled("MIDI inputs  (controllers, keyboards…)", self.src_list)
        dst_box = self._titled("MIDI outputs  (synths, sound modules…)", self.dst_list)

        mid = QVBoxLayout()
        mid.addStretch()
        self.connect_btn = QPushButton("Connect  →")
        self.connect_btn.setToolTip("Route the selected input to the selected output")
        self.connect_btn.setMinimumHeight(40)
        self.connect_btn.clicked.connect(self.add_route)
        mid.addWidget(self.connect_btn)
        mid.addStretch()

        pl.addWidget(src_box, 1)
        pl.addLayout(mid)
        pl.addWidget(dst_box, 1)
        self.src_list.itemSelectionChanged.connect(self._sync_buttons)
        self.dst_list.itemSelectionChanged.connect(self._sync_buttons)
        self.src_list.itemDoubleClicked.connect(lambda *_: self.add_route())
        self.dst_list.itemDoubleClicked.connect(lambda *_: self.add_route())

        routes = QWidget()
        rl = QVBoxLayout(routes)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("<b>Connections</b>"))
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setIconSize(QSize(14, 14))
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(lambda r, c: self.edit_route())
        self.table.itemSelectionChanged.connect(self._sync_buttons)
        self.table.itemChanged.connect(self._toggled)
        rl.addWidget(self.table)

        btns = QHBoxLayout()
        self.edit_btn = QPushButton(QIcon.fromTheme("configure"), "Settings…")
        self.edit_btn.clicked.connect(self.edit_route)
        self.del_btn = QPushButton(QIcon.fromTheme("edit-delete"), "Remove")
        self.del_btn.clicked.connect(self.remove_route)
        panic = QPushButton(QIcon.fromTheme("dialog-warning"), "Panic (all notes off)")
        panic.clicked.connect(self.engine.panic)
        btns.addWidget(self.edit_btn)
        btns.addWidget(self.del_btn)
        btns.addStretch()
        btns.addWidget(panic)
        rl.addLayout(btns)

        split = QSplitter(Qt.Vertical)
        split.addWidget(ports)
        split.addWidget(routes)
        split.setSizes([280, 280])
        root.addWidget(split)
        self.setCentralWidget(central)
        self.statusBar()
        self._sync_buttons()

    @staticmethod
    def _titled(title: str, widget) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(f"<b>{title}</b>"))
        lay.addWidget(widget)
        return w

    def _build_menu(self):
        file = self.menuBar().addMenu("&File")
        quit_act = QAction(QIcon.fromTheme("application-exit"), "&Quit", self)
        quit_act.setShortcut("Ctrl+Q")
        quit_act.triggered.connect(self.quit)
        file.addAction(quit_act)

        opts = self.menuBar().addMenu("&Settings")
        self.tray_act = QAction("Keep running in system tray when closed", self, checkable=True)
        self.tray_act.setChecked(self.settings.minimize_to_tray)
        self.tray_act.toggled.connect(self._set_tray_pref)
        self.autostart_act = QAction("Start at login (hidden in tray)", self, checkable=True)
        self.autostart_act.setChecked(autostart.enabled())
        self.autostart_act.toggled.connect(self._set_autostart)
        opts.addAction(self.tray_act)
        opts.addAction(self.autostart_act)
        opts.addSeparator()
        theme_menu = opts.addMenu("&Theme")
        group = QActionGroup(self)
        for key, text in (("dark", "Dark"), ("light", "Light"),
                          ("system", "Follow system (KDE colour scheme)" if LINUX else "Follow system")):
            a = QAction(text, self, checkable=True)
            a.setChecked(self.settings.theme == key)
            a.triggered.connect(lambda _=False, k=key: self._set_theme(k))
            group.addAction(a)
            theme_menu.addAction(a)

        helpm = self.menuBar().addMenu("&Help")
        about = QAction(QIcon.fromTheme("help-about"), f"About {APP_NAME}", self)
        about.triggered.connect(lambda: QMessageBox.about(
            self, APP_NAME,
            f"<h3>{APP_NAME}</h3><p>Connect MIDI controllers to synths.</p>"
            + ("<p><b>Direct</b> connections are routed by ALSA/PipeWire with no "
               "added latency. <b>Processed</b> connections pass through this app "
               "so they can be filtered, remapped and transposed.</p>" if LINUX else
               "<p><b>Direct</b> connections pass everything on unchanged. "
               "<b>Processed</b> connections can be filtered, remapped and "
               "transposed.</p>") +
            f"<p>Settings: {self.settings.path}</p>"))
        helpm.addAction(about)
        add_tutor_action(helpm, self, APP_NAME, "midibridge", "midi-bridge")
        add_support_actions(helpm, self, APP_NAME)

    def _build_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        menu.addAction("Show / hide", self._toggle_visible)
        menu.addAction("Panic (all notes off)", self.engine.panic)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        self.tray.setContextMenu(menu)
        if not MAC:            # a click opens the menu there
            self.tray.activated.connect(
                lambda r: self._toggle_visible() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    # ---------------------------------------------------------- ports
    def refresh(self, force: bool = False):
        sources, dests = self.engine.list_ports()
        if force or sources != self.sources or dests != self.dests:
            self.sources, self.dests = sources, dests
            self._fill(self.src_list, sources)
            self._fill(self.dst_list, dests)
        self._apply_routes()

    def _fill(self, lst: QListWidget, ports):
        keep = lst.currentItem().data(Qt.UserRole).key if lst.currentItem() else None
        lst.clear()
        for p in ports:
            it = QListWidgetItem(p.ref.label)
            it.setData(Qt.UserRole, p.ref)
            it.setToolTip(p.tip)
            lst.addItem(it)
            if p.ref.key == keep:
                lst.setCurrentItem(it)
        if not ports:
            it = QListWidgetItem("(nothing found – plug in a device or start a synth)")
            it.setFlags(Qt.NoItemFlags)
            lst.addItem(it)

    def _find(self, ports, ref: PortRef):
        for p in ports:
            if p.ref.key == ref.key:
                return p
        return None

    def _apply_routes(self):
        active = set()
        changed = False
        for r in self.settings.routes:
            src = self._find(self.sources, r.source)
            dst = self._find(self.dests, r.dest)
            st = self.engine.apply(r, src, dst)
            self.route_src[r.id] = src.addr if (src and st == "live") else None
            if st == "live":
                active.add(src.addr)
            if self.status.get(r.id) != st:
                self.status[r.id] = st
                changed = True
        self.engine.sync_monitors(active)
        if changed or self.table.rowCount() != len(self.settings.routes):
            self._fill_table()

    # --------------------------------------------------------- routes
    def _fill_table(self):
        sel = self._selected_route()
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.settings.routes))
        for row, r in enumerate(self.settings.routes):
            on = QTableWidgetItem()
            on.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            on.setCheckState(Qt.Checked if r.enabled else Qt.Unchecked)
            on.setData(Qt.UserRole, r.id)
            self.table.setItem(row, 0, on)
            act = QTableWidgetItem()
            act.setIcon(self.led_off)
            act.setToolTip("MIDI activity")
            self.table.setItem(row, 1, act)
            self.table.setItem(row, 2, QTableWidgetItem(r.source.label))
            self.table.setItem(row, 3, QTableWidgetItem(r.dest.label))
            mode = "Direct" if r.mode == "direct" else "Processed" + self._proc_summary(r.processing)
            self.table.setItem(row, 4, QTableWidgetItem(mode))
            st = self.status.get(r.id, "")
            text = {"live": "Connected", "waiting": "Waiting for device…", "off": "Off"}.get(st, st)
            item = QTableWidgetItem(text)
            if st == "live":
                item.setForeground(QColor("#27ae60"))
            elif st.startswith("error") or st == "waiting":
                item.setForeground(QColor("#f67400") if st == "waiting" else QColor("#da4453"))
            self.table.setItem(row, 5, item)
            if r.id == (sel.id if sel else None):
                self.table.selectRow(row)
        self.table.blockSignals(False)
        self._sync_buttons()

    @staticmethod
    def _proc_summary(p: Processing) -> str:
        bits = []
        if p.in_channel:
            bits.append(f"in ch{p.in_channel}")
        if p.out_channel:
            bits.append(f"→ ch{p.out_channel}")
        if p.transpose:
            bits.append(f"{p.transpose:+d} st")
        if p.fixed_velocity:
            bits.append(f"vel={p.fixed_velocity}")
        elif p.velocity_scale != 100:
            bits.append(f"vel {p.velocity_scale}%")
        blocked = [n for a, n in [("pass_notes", "notes"), ("pass_cc", "CC"),
                                  ("pass_pitchbend", "bend"), ("pass_program", "PC"),
                                  ("pass_aftertouch", "AT"), ("pass_clock", "clock"),
                                  ("pass_sysex", "SysEx")] if not getattr(p, a)]
        if blocked:
            bits.append("no " + "/".join(blocked))
        return f" ({', '.join(bits)})" if bits else ""

    def _selected_route(self) -> Route | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        rid = item.data(Qt.UserRole) if item else None
        return next((r for r in self.settings.routes if r.id == rid), None)

    def _sync_buttons(self):
        ok = bool(self.src_list.currentItem() and self.src_list.currentItem().data(Qt.UserRole)
                  and self.dst_list.currentItem() and self.dst_list.currentItem().data(Qt.UserRole))
        self.connect_btn.setEnabled(ok)
        has = self._selected_route() is not None
        self.edit_btn.setEnabled(has)
        self.del_btn.setEnabled(has)

    def add_route(self):
        si, di = self.src_list.currentItem(), self.dst_list.currentItem()
        if not (si and di and si.data(Qt.UserRole) and di.data(Qt.UserRole)):
            return
        src, dst = si.data(Qt.UserRole), di.data(Qt.UserRole)
        if any(r.source.key == src.key and r.dest.key == dst.key for r in self.settings.routes):
            self.statusBar().showMessage("That connection already exists.", 4000)
            return
        self.settings.routes.append(Route(source=src, dest=dst))
        self._save_and_apply()
        self.statusBar().showMessage(f"Connected {src.label} → {dst.label}", 4000)

    def edit_route(self):
        r = self._selected_route()
        if not r:
            return
        dlg = RouteDialog(r, self)
        if dlg.exec() == QDialog.Accepted:
            new = dlg.result_route()
            i = self.settings.routes.index(r)
            self.settings.routes[i] = new
            self.status.pop(new.id, None)
            self._save_and_apply()

    def remove_route(self):
        r = self._selected_route()
        if not r:
            return
        self.engine.remove(r.id)
        self.settings.routes.remove(r)
        self.status.pop(r.id, None)
        self._save_and_apply()

    def _toggled(self, item: QTableWidgetItem):
        if item.column() != 0:
            return
        rid = item.data(Qt.UserRole)
        for r in self.settings.routes:
            if r.id == rid:
                r.enabled = item.checkState() == Qt.Checked
        self._save_and_apply()

    def _save_and_apply(self):
        self.settings.save()
        self._apply_routes()
        self._fill_table()

    # ------------------------------------------------------- activity
    def _update_activity(self):
        act = dict(self.engine.activity)
        hot = {a for a, n in act.items() if self._last_activity.get(a) != n}
        self._last_activity = act
        for row, r in enumerate(self.settings.routes):
            if row >= self.table.rowCount():
                break
            if self.route_src.get(r.id) in hot:
                self._lit[r.id] = 3
            n = self._lit.get(r.id, 0)
            item = self.table.item(row, 1)
            if item is None:
                continue
            want = self.led_on if n > 0 else self.led_off
            if n > 0:
                self._lit[r.id] = n - 1
            if item.icon().cacheKey() != want.cacheKey():
                item.setIcon(want)

    # ------------------------------------------------- tray / closing
    def _toggle_visible(self):
        if self.isVisible():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _set_theme(self, theme: str):
        self.settings.theme = theme
        self.settings.save()
        apply_theme(QApplication.instance(), theme)
        self._fill_table()

    def _set_tray_pref(self, on: bool):
        self.settings.minimize_to_tray = on
        self.settings.save()

    def _set_autostart(self, on: bool):
        autostart.set_enabled(on)

    def closeEvent(self, e):
        if not self._quitting and self.tray and self.settings.minimize_to_tray:
            self.hide()
            self.tray.showMessage(APP_NAME, "Still running – connections stay active.",
                                  app_icon(), 2500)
            e.ignore()
            return
        self.quit()
        e.accept()

    def quit(self):
        if self._quitting:
            return
        self._quitting = True
        self.poll.stop()
        self.blink.stop()
        self.settings.save()
        self.engine.close()
        QApplication.quit()


class App(QApplication):
    """When macOS or Windows asks the app to quit (logging out, or Quit in the Dock),
    it quits, rather than hiding in the tray and holding the logout up."""
    win = None                 # set on those systems only

    def event(self, ev) -> bool:
        if ev.type() == QEvent.Quit and self.win:
            self.win.quit()
        return super().event(ev)


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    app = App(argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)

    if "--demo" in argv:
        from .demo import DemoEngine
        engine = DemoEngine()
    else:
        try:
            if LINUX:
                from .engine import Engine
            else:
                from .engine_portable import Engine
            engine = Engine()
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(None, APP_NAME,
                                 "Could not open the ALSA sequencer.\n\n"
                                 f"{e}\n\nIs the snd-seq kernel module loaded "
                                 "and PipeWire/ALSA running?" if LINUX else
                                 f"Could not start MIDI.\n\n{e}")
            return 1

    settings = Settings.load()
    apply_theme(app, settings.theme)
    win = MainWindow(engine, settings)
    hidden = "--hidden" in argv or win.settings.start_hidden
    if not (hidden and win.tray):
        win.show()
    if not LINUX:
        app.win = win
    if MAC:
        # a click on the Dock icon brings the window back (not while starting hidden)
        QTimer.singleShot(3000 if hidden else 0, win, lambda: app.applicationStateChanged.connect(
            lambda st: win.show() if st == Qt.ApplicationActive and not win.isVisible() else None))
    return app.exec()
