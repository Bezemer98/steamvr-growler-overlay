"""Large-button Growler EW control panel for the SteamVR overlay."""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .worker import NetworkWorker


STYLE = """
QWidget { background: #121416; color: #f2f4f5; font-family: 'Segoe UI'; font-size: 16px; }
QWidget#panel { background: #121416; }
QLabel#title { font-size: 23px; font-weight: 700; }
QLabel#section { color: #b4b9bd; font-size: 14px; font-weight: 600; padding-top: 4px; }
QLabel#statusPill { color: #00e080; background: #082b1c; border-radius: 12px; padding: 6px 12px; font-weight: 700; }
QLabel#muted { color: #9ca2a7; }
QLabel#danger { color: #ff744f; background: #32190f; border-radius: 10px; padding: 6px 10px; }
QTabWidget::pane { border: 1px solid #282c30; border-radius: 8px; top: -1px; }
QTabBar::tab { background: #1b1f22; color: #adb3b7; border: 1px solid #30353a; padding: 12px 18px; min-width: 130px; }
QTabBar::tab:selected { background: #1b3328; color: #38e890; border-color: #38e890; }
QPushButton, QCheckBox { background: #252b30; border: 1px solid #48515a; border-radius: 8px; padding: 12px; font-weight: 700; }
QPushButton { min-height: 42px; }
QPushButton:hover, QCheckBox:hover { border-color: #8a959c; background: #2d343a; }
QPushButton:checked, QCheckBox:checked { background: #1a382b; border-color: #3be38f; color: #f6fff9; }
QPushButton:disabled, QCheckBox:disabled { color: #70777c; background: #1b1f22; border-color: #2a2f33; }
QPushButton#transmit { background: #16402d; border-color: #30d981; }
QPushButton#stop { background: #3b1f20; border-color: #a95252; }
QFrame#card { border: 1px solid #303539; border-radius: 10px; background: #171a1d; }
QLabel#emitter { font-weight: 600; }
QLabel#range { font-size: 24px; font-weight: 700; }
QScrollArea { border: 0; }
"""


def load_settings(path: Path) -> dict:
    settings = json.loads(path.read_text(encoding="utf-8"))
    for key in ("host",):
        if not settings.get(key):
            raise ValueError(f"Missing '{key}' in {path}")
    if not settings.get("token"):
        # Store each pilot's credentials separately from the shared server profile.
        private_path = path.with_name(path.stem + ".pilot.local.json")
        if private_path.exists():
            credentials = json.loads(private_path.read_text(encoding="utf-8"))
        else:
            credentials = {"token": secrets.token_hex(16), "pair_code": secrets.token_hex(16)}
            with private_path.open("x", encoding="utf-8") as output:
                json.dump(credentials, output, indent=2)
        settings.update({key: credentials[key] for key in ("token", "pair_code")})
    if settings.get("ca_file"):
        ca_path = Path(settings["ca_file"]).expanduser()
        if not ca_path.is_absolute():
            ca_path = (path.parent / ca_path).resolve()
        settings["ca_file"] = str(ca_path)
    return settings


class Panel(QWidget):
    def __init__(self, worker: NetworkWorker) -> None:
        super().__init__()
        self.worker = worker
        self.status: dict = {"ready": False, "message": "Waiting for server"}
        self.targets: list[dict] = []
        self.link_up = False
        self.overlay = None
        self._target_checks: list[QCheckBox] = []
        self._last_message = ""
        self._overlay_visible = True
        self.setObjectName("panel")
        self.setWindowTitle("Growler EW Control")
        self.resize(1280, 960)
        self.setStyleSheet(STYLE)
        self._build()
        worker.link_changed.connect(self._link_changed)
        worker.status_received.connect(self._status_received)
        worker.targets_received.connect(self._targets_received)
        worker.command_finished.connect(self._command_finished)
        self._set_controls_enabled(False)

        self._vr_poll = QTimer(self)
        self._vr_poll.timeout.connect(self._poll_vr)
        self._vr_poll.start(30)
        self._render_timer = QTimer(self)
        self._render_timer.timeout.connect(self._render_overlay)
        self._render_timer.start(66)

        QShortcut(QKeySequence("Ctrl+Shift+F9"), self, activated=self._toggle_overlay)
        QShortcut(QKeySequence("Ctrl+Shift+F8"), self, activated=self._recenter_overlay)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        header_host = QWidget()
        header_host.setProperty("vrPlacementRole", "move")
        header = QHBoxLayout(header_host)
        header.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel("◉  GROWLER · drag to move · wheel to scale")
        self.title.setObjectName("title")
        header.addWidget(self.title)
        header.addStretch(1)
        self.link_badge = QLabel("MP LINK · CONNECTING")
        self.link_badge.setObjectName("statusPill")
        header.addWidget(self.link_badge)
        self.mouse_badge = QLabel("VR MOUSE · OFF")
        self.mouse_badge.setObjectName("muted")
        header.addWidget(self.mouse_badge)
        root.addWidget(header_host)

        self.slot_status = QLabel("Waiting for an authenticated pilot slot")
        self.slot_status.setWordWrap(True)
        self.slot_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.slot_status.setObjectName("muted")
        root.addWidget(self.slot_status)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self.tabs.addTab(self._build_main_tab(), "MAIN")
        self.tabs.addTab(self._build_targeting_tab(), "TARGETING")
        self.tabs.addTab(self._build_rwr_tab(), "RWR / HTS")
        self.tabs.addTab(self._build_advanced_tab(), "ADVANCED")

        self.footer = QLabel("Control link uses TLS · F10 menu remains available")
        self.footer.setObjectName("muted")
        footer_row = QHBoxLayout()
        footer_row.addWidget(self.footer, 1)
        self.recenter_button = QPushButton("Recenter VR kneeboard")
        self.recenter_button.setEnabled(False)
        self.recenter_button.clicked.connect(self._recenter_overlay)
        footer_row.addWidget(self.recenter_button)
        self.reset_layout_button = QPushButton("Reset VR layout")
        self.reset_layout_button.setEnabled(False)
        self.reset_layout_button.clicked.connect(self._reset_overlay_layout)
        footer_row.addWidget(self.reset_layout_button)
        self.resize_grip = QLabel("↘ Drag to resize")
        self.resize_grip.setObjectName("muted")
        self.resize_grip.setProperty("vrPlacementRole", "resize")
        self.resize_grip.setMinimumWidth(145)
        footer_row.addWidget(self.resize_grip)
        root.addLayout(footer_row)

    def _section(self, text: str) -> QLabel:
        label = QLabel(text.upper())
        label.setObjectName("section")
        return label

    def _row(self, title: str, values: list[tuple[str, str, str]], columns: int | None = None) -> tuple[QWidget, list[QPushButton]]:
        wrap = QWidget()
        grid = QGridLayout(wrap)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        buttons: list[QPushButton] = []
        ncols = columns or len(values)
        for index, (label, action, value) in enumerate(values):
            button = QPushButton(label)
            button.setCheckable(bool(value))
            button.setProperty("action", action)
            button.setProperty("value", value)
            button.clicked.connect(lambda checked=False, a=action, v=value: self._send(a, v))
            grid.addWidget(button, index // ncols, index % ncols)
            buttons.append(button)
        return wrap, buttons

    def _build_main_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)
        layout.addWidget(self._section("Transmission"))
        row, self.xmit_buttons = self._row("", [
            ("OFF", "xmit", "OFF"), ("TRANSMIT", "xmit", "ON")])
        self.xmit_buttons[0].setObjectName("stop")
        self.xmit_buttons[1].setObjectName("transmit")
        layout.addWidget(row)

        layout.addWidget(self._section("Jamming configuration · power"))
        row, self.power_buttons = self._row("", [
            ("LOW", "power", "LOW"), ("NORMAL", "power", "NORM"), ("HIGH", "power", "HIGH")])
        layout.addWidget(row)

        layout.addWidget(self._section("Jammer preset"))
        row, self.preset_buttons = self._row("", [
            ("ALL OFFENSIVE", "preset", "OFFENSIVE"),
            ("BALANCED", "preset", "BALANCED"),
            ("ALL DEFENSIVE", "preset", "DEFENSIVE")])
        layout.addWidget(row)

        layout.addWidget(self._section("Targeting"))
        row, self.targeting_buttons = self._row("", [
            ("AUTO TARGET", "targeting", "AUTO"), ("MANUAL TARGET", "targeting", "MANUAL")])
        layout.addWidget(row)

        layout.addWidget(self._section("Jammed emitter status · live script data"))
        self.jammed_panel = QFrame()
        self.jammed_panel.setObjectName("card")
        jam_layout = QVBoxLayout(self.jammed_panel)
        jam_layout.setContentsMargins(14, 10, 14, 10)
        self.jammed_text = QLabel("No live emitter status")
        self.jammed_text.setObjectName("muted")
        self.jammed_text.setWordWrap(True)
        jam_layout.addWidget(self.jammed_text)
        layout.addWidget(self.jammed_panel, 1)

        row, self.clear_button = self._row("", [("CLEAR SELECTED TARGETS", "clear_targets", "")], 1)
        layout.addWidget(row)
        return tab

    def _build_targeting_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)
        layout.addWidget(self._section("Targeting mode"))
        row, self.targeting_page_buttons = self._row("", [
            ("AUTO", "targeting", "AUTO"), ("MANUAL", "targeting", "MANUAL")])
        layout.addWidget(row)
        layout.addWidget(self._section("Eligible emitter groups · selected groups use OFF channels"))
        self.target_list = QVBoxLayout()
        self.target_list.setSpacing(8)
        self.target_host = QWidget()
        self.target_host.setLayout(self.target_list)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.target_host)
        layout.addWidget(scroll, 1)
        row, self.target_clear_button = self._row("", [("CLEAR SELECTED TARGETS", "clear_targets", "")], 1)
        layout.addWidget(row)
        return tab

    def _build_rwr_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)
        layout.addWidget(self._section("RWR / HTS feed"))
        row, self.rwr_buttons = self._row("", [
            ("ON", "rwr", "ON"), ("OFF", "rwr", "OFF")])
        layout.addWidget(row)
        layout.addWidget(self._section("Marker behavior"))
        row, self.rwr_mode_buttons = self._row("", [
            ("NORMAL", "rwr_mode", "NORMAL"), ("STICKY", "rwr_mode", "STICKY")])
        layout.addWidget(row)
        row, self.clear_markers_buttons = self._row("", [
            ("CLEAR MARKERS", "clear_markers", "")], 1)
        layout.addWidget(row)
        layout.addStretch(1)
        return tab

    def _build_advanced_tab(self) -> QWidget:
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(8, 8, 8, 8)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(10)

        def add_section(label: str, values: list[tuple[str, str, str]], columns: int = 3) -> list[QPushButton]:
            layout.addWidget(self._section(label))
            row, buttons = self._row(label, values, columns)
            layout.addWidget(row)
            return buttons

        self.display_buttons = add_section("Status display", [
            ("COMPACT", "display", "COMPACT"), ("FULL", "display", "FULL")], 2)
        self.loadout_buttons = add_section("Loadout", [
            ("1× ALQ-99", "loadout", "1xALQ99"),
            ("2× ALQ-99", "loadout", "2xALQ99"),
            ("3× ALQ-99", "loadout", "3xALQ99"),
            ("2× ALQ-249", "loadout", "2xALQ249"),
            ("2× ALQ-249 + 1× ALQ-99", "loadout", "2xALQ249_1xALQ99"),
        ])
        self.band_buttons = add_section("Band", [
            ("BOTH", "band", "BOTH"), ("S-BAND", "band", "S-BAND"), ("X-BAND", "band", "X-BAND")])
        self.bias_buttons = add_section("Offensive bias", [
            ("AUTO", "offensive_bias", "AUTO"), ("FORWARD", "offensive_bias", "FORWARD"),
            ("LEFT", "offensive_bias", "LEFT"), ("RIGHT", "offensive_bias", "RIGHT"),
            ("AFT", "offensive_bias", "AFT")])
        self.def_sector_buttons = add_section("Defensive sector", [
            ("ANY", "defensive_sector", "ANY"), ("FORWARD", "defensive_sector", "FORWARD"),
            ("LEFT", "defensive_sector", "LEFT"), ("RIGHT", "defensive_sector", "RIGHT"),
            ("AFT", "defensive_sector", "AFT")])
        self.message_buttons = add_section("Message level", [
            ("LOW", "messages", "LOW"), ("NORMAL", "messages", "NORM"), ("DEBUG", "messages", "DEBUG")])
        row, self.reset_button = self._row("", [("RESET DEFAULTS", "reset_defaults", "")], 1)
        layout.addWidget(row)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        return tab

    def _all_buttons(self) -> list[QPushButton]:
        names = ("xmit_buttons", "power_buttons", "preset_buttons", "targeting_buttons",
                 "clear_button", "targeting_page_buttons", "target_clear_button", "rwr_buttons",
                 "rwr_mode_buttons", "clear_markers_buttons", "display_buttons", "loadout_buttons",
                 "band_buttons", "bias_buttons", "def_sector_buttons", "message_buttons", "reset_button")
        result: list[QPushButton] = []
        for name in names:
            value = getattr(self, name, None)
            if isinstance(value, list):
                result.extend(value)
            elif isinstance(value, tuple):
                result.extend(value)
            elif isinstance(value, QPushButton):
                result.append(value)
        return result

    def _set_controls_enabled(self, enabled: bool) -> None:
        for button in self._all_buttons():
            button.setEnabled(enabled)
        for check in self._target_checks:
            check.setEnabled(enabled and self.status.get("targetingMode") == "MANUAL")

    def _send(self, action: str, value: str) -> None:
        if not self.worker.submit(action, value):
            self._set_message("No authenticated server link")

    def _link_changed(self, connected: bool, detail: str) -> None:
        self.link_up = connected
        self.link_badge.setText("MP LINK · ONLINE" if connected else "MP LINK · OFFLINE")
        if connected:
            self.link_badge.setObjectName("statusPill")
            self.slot_status.setText("Authenticated · waiting for an active Growler slot")
        else:
            self.link_badge.setObjectName("danger")
            self.slot_status.setText(f"Server connection: {detail}")
            self.status = {"ready": False}
        self.link_badge.style().unpolish(self.link_badge)
        self.link_badge.style().polish(self.link_badge)
        self._set_controls_enabled(connected and self.status.get("ready", False))

    def _status_received(self, status: dict) -> None:
        self.status = status
        ready = bool(status.get("ready")) and self.link_up
        if ready:
            self.slot_status.setText(
                f"{status.get('player', 'Pilot')} · {status.get('unit', 'Growler')} · "
                f"Heat {float(status.get('heat', 0)):.0f}% · "
                f"OFF {status.get('offPods', 0)} / DEF {status.get('defPods', 0)}"
            )
            remaining = float(status.get("lockoutSeconds", 0))
            if remaining > 0:
                self.slot_status.setText(self.slot_status.text() + f" · COOLING {remaining:.0f}s")
        else:
            self.slot_status.setText(status.get("message", "Occupy a Growler slot to enable controls"))
        self._set_controls_enabled(ready)
        self._set_active(self.xmit_buttons, "ON" if status.get("xmit") else "OFF")
        self._set_active(self.power_buttons, status.get("power"))
        self._set_active(self.preset_buttons, status.get("preset"))
        self._set_active(self.targeting_buttons + self.targeting_page_buttons, status.get("targetingMode"))
        self._set_active(self.rwr_buttons, "ON" if status.get("rwr") else "OFF")
        self._set_active(self.rwr_mode_buttons, status.get("rwrMode"))
        self._set_active(self.display_buttons, status.get("displayMode"))
        self._set_active(self.loadout_buttons, status.get("loadout"))
        self._set_active(self.band_buttons, status.get("band"))
        self._set_active(self.bias_buttons, status.get("offensiveBias"))
        self._set_active(self.def_sector_buttons, status.get("defensiveSector"))
        self._set_active(self.message_buttons, status.get("messages"))
        jammed = status.get("jammedSams") or []
        self.jammed_text.setText("\n".join(str(line) for line in jammed) if jammed else "No jammed emitters reported by the script")

    def _targets_received(self, targets: list) -> None:
        self.targets = targets
        while self.target_list.count():
            item = self.target_list.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self._target_checks.clear()
        if not targets:
            label = QLabel("No eligible emitters in the live script feed")
            label.setObjectName("muted")
            self.target_list.addWidget(label)
            return
        for target in targets:
            name = str(target.get("name", "Unknown emitter"))
            distance = target.get("rangeNm")
            suffix = f"  ·  {float(distance):.0f} NM" if isinstance(distance, (float, int)) else ""
            checkbox = QCheckBox(name + suffix)
            checkbox.setChecked(bool(target.get("selected")))
            checkbox.toggled.connect(lambda checked, group=name: self._send("target", group))
            checkbox.setEnabled(self.link_up and self.status.get("ready", False)
                                and self.status.get("targetingMode") == "MANUAL")
            self.target_list.addWidget(checkbox)
            self._target_checks.append(checkbox)
        self.target_list.addStretch(1)

    def _set_active(self, buttons: list[QPushButton], value: str | None) -> None:
        for button in buttons:
            option = button.property("value")
            button.setChecked(option == value)

    def _command_finished(self, action: str, value: str, ok: bool, message: str) -> None:
        if not ok:
            self._set_message(message or f"{action} rejected")
        elif action in ("xmit", "preset", "targeting"):
            self._set_message(message)

    def _set_message(self, message: str) -> None:
        self.footer.setText(message)
        self._last_message = message

    def attach_overlay(self, overlay) -> None:
        self.overlay = overlay
        self.recenter_button.setEnabled(True)
        self.reset_layout_button.setEnabled(True)

    def _reset_overlay_layout(self):
        if self.overlay is not None:
            try:
                self.overlay.reset_layout()
                self._set_message("VR kneeboard restored to its default size and placement")
            except Exception as exc:
                self._set_message(f"VR placement: {exc}")

    def _recenter_overlay(self) -> None:
        if self.overlay is not None:
            try:
                if self.overlay.recenter():
                    self._set_message("VR kneeboard placed below/right of your seated view")
                else:
                    self._set_message("Waiting for headset tracking; wear the headset and retry")
            except Exception as exc:
                self._set_message(f"VR placement: {exc}")

    def _poll_vr(self) -> None:
        if self.overlay is not None:
            try:
                self.overlay.poll_input()
                status = self.overlay.mouse_capture_status
                self.mouse_badge.setText(status)
                self.mouse_badge.setStyleSheet("color: #38e890;" if "CAPTURED" in status else "color: #9ca2a7;")
            except Exception as exc:
                self.overlay.release_mouse()
                self.mouse_badge.setText("VR MOUSE · RELEASED")
                self._set_message(f"VR input: {exc}")

    def _render_overlay(self) -> None:
        if self.overlay is not None:
            try:
                self.overlay.update_texture()
            except Exception as exc:
                self._set_message(f"VR overlay: {exc}")

    def _toggle_overlay(self) -> None:
        if self.overlay is not None:
            self._overlay_visible = not self._overlay_visible
            self.overlay.set_visible(self._overlay_visible)


def main() -> int:
    parser = argparse.ArgumentParser(description="Growler EW SteamVR panel")
    parser.add_argument("--config", type=Path, required=True, help="private pilot JSON config")
    parser.add_argument("--desktop", action="store_true", help="show the UI without connecting to SteamVR")
    parser.add_argument("--vr-mouse-mode", choices=("toggle", "gaze"), default="toggle",
                        help="toggle with global Ctrl+Shift+F10 (default), or capture by head direction")
    args = parser.parse_args()
    try:
        settings = load_settings(args.config)
    except Exception as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    app = QApplication(sys.argv[:1])
    worker = NetworkWorker(settings)
    panel = Panel(worker)
    panel.show()
    worker.start()
    overlay = None
    if not args.desktop:
        try:
            from .vr_overlay import SteamVrOverlay
            overlay = SteamVrOverlay(panel, settings.get("vr"),
                                     args.config.with_name(args.config.stem + ".vr.local.json"),
                                     args.config.with_name("input-gate.local.json"),
                                     mouse_mode=args.vr_mouse_mode)
            panel.attach_overlay(overlay)
        except Exception as exc:
            panel._set_message(f"SteamVR overlay unavailable: {exc}")
    result = app.exec()
    worker.stop()
    if overlay is not None:
        overlay.close()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
