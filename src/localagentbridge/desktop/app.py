"""Optional PySide6 desktop entry point (requires `pip install .[desktop]`)."""

from __future__ import annotations


def launch_desktop() -> int:
    """Launch minimal PySide6 window if installed, otherwise fail cleanly."""
    try:
        from PySide6.QtWidgets import QApplication, QLabel, QMainWindow  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is not installed. Install optional desktop extras: pip install '.[desktop]'"
        ) from exc

    app = QApplication([])
    window = QMainWindow()
    window.setWindowTitle("LocalAgentBridge")
    window.setCentralWidget(QLabel("LocalAgentBridge — Local-first task & approval console"))
    window.resize(640, 400)
    window.show()
    return int(app.exec())
