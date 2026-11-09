"""Interactive controller binding used by the Windows client installer."""

import argparse
from pathlib import Path
import sys

from .hotas import Controllers, binding_path, load_binding, save_binding


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QVBoxLayout

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    path = binding_path(parser.parse_args().profile)
    app = QApplication(sys.argv[:1])
    dialog = QDialog()
    dialog.setWindowTitle("Growler EW · Controller binding")
    layout = QVBoxLayout(dialog)
    instructions = QLabel("Press a button or hat direction on any connected game controller.")
    layout.addWidget(instructions)
    try:
        selected = load_binding(path)
    except (ValueError, TypeError, OSError):
        selected = None
    status = QLabel(f"Current binding: {selected.label}" if selected else "No controller button assigned.")
    layout.addWidget(status)
    buttons = QDialogButtonBox()
    save = buttons.addButton("Save binding", QDialogButtonBox.ButtonRole.AcceptRole)
    skip = buttons.addButton("Keep current / Skip", QDialogButtonBox.ButtonRole.RejectRole)
    clear = buttons.addButton("Clear binding", QDialogButtonBox.ButtonRole.ResetRole)
    save.setEnabled(False)
    clear.setEnabled(path.is_file())
    layout.addWidget(buttons)

    try:
        controllers = Controllers()
    except (ImportError, AttributeError, OSError, RuntimeError) as exc:
        status.setText(f"Controller input unavailable. You can still install Growler.\n{exc}")
        controllers = None

    def listen():
        nonlocal selected
        for button in controllers.presses():
            selected = button
            status.setText(f"Selected: {button.label}")
            save.setEnabled(True)

    def finish(write):
        try:
            if write:
                save_binding(path, selected)
            else:
                path.unlink(missing_ok=True)
        except OSError as exc:
            status.setText(f"Could not update the binding: {exc}")
            return
        dialog.accept()

    save.clicked.connect(lambda: finish(True))
    skip.clicked.connect(dialog.reject)
    clear.clicked.connect(lambda: finish(False))
    timer = QTimer(dialog)
    if controllers:
        timer.timeout.connect(listen)
        timer.start(25)
    try:
        dialog.exec()
    finally:
        timer.stop()
        if controllers:
            controllers.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
