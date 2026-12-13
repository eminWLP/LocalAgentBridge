"""Desktop stylesheet and programmatic application icon (zero binary assets)."""

from __future__ import annotations

from typing import Any

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f172a;
    color: #e2e8f0;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
#Sidebar {
    background-color: #111c33;
    border-right: 1px solid #1e293b;
}
#AppTitle {
    font-size: 15px;
    font-weight: 700;
    color: #f8fafc;
}
#AppSubTitle {
    font-size: 11px;
    color: #94a3b8;
}
QListWidget#NavList {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#NavList::item {
    padding: 10px 14px;
    border-radius: 6px;
    margin: 2px 8px;
    color: #cbd5e1;
}
QListWidget#NavList::item:selected {
    background-color: #1d4ed8;
    color: #ffffff;
    font-weight: 600;
}
QListWidget#NavList::item:hover:!selected {
    background-color: #1e293b;
}
QFrame.Card {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 8px;
}
QLabel.CardTitle {
    font-size: 11px;
    font-weight: 600;
    color: #94a3b8;
    text-transform: uppercase;
}
QLabel.CardValue {
    font-size: 18px;
    font-weight: 700;
    color: #f8fafc;
}
QLineEdit, QTextEdit, QComboBox, QListWidget {
    background-color: #0b1220;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 8px;
    color: #f1f5f9;
}
QPushButton {
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #1d4ed8;
}
QPushButton:disabled {
    background-color: #1e293b;
    color: #64748b;
}
QPushButton.Secondary {
    background-color: #334155;
    color: #f1f5f9;
}
QPushButton.Danger {
    background-color: #b91c1c;
    color: #ffffff;
}
QPushButton.Success {
    background-color: #15803d;
    color: #ffffff;
}
"""


def create_lab_icon() -> Any:
    """Paint a crisp 64x64 LocalAgentBridge badge icon using QtGui."""
    from PySide6 import QtCore, QtGui

    pixmap = QtGui.QPixmap(64, 64)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setBrush(QtGui.QColor("#1d4ed8"))
    painter.setPen(QtGui.QPen(QtGui.QColor("#38bdf8"), 2))
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)

    font = QtGui.QFont("Segoe UI", 18, QtGui.QFont.Weight.Bold)
    painter.setFont(font)
    painter.setPen(QtGui.QColor("#f8fafc"))
    painter.drawText(pixmap.rect(), QtCore.Qt.AlignmentFlag.AlignCenter, "LAB")
    painter.end()
    return QtGui.QIcon(pixmap)
