"""Unified diff syntax highlighter for the Approvals & Diff viewer."""

from __future__ import annotations

from typing import Any


def attach_diff_highlighter(document: Any) -> Any:
    """Attach a Qt QSyntaxHighlighter for unified diffs (+, -, @@) to *document*."""
    from PySide6 import QtGui

    class _UnifiedDiffHighlighter(QtGui.QSyntaxHighlighter):
        def __init__(self, doc: Any) -> None:
            super().__init__(doc)
            self._add_fmt = QtGui.QTextCharFormat()
            self._add_fmt.setForeground(QtGui.QColor("#4ade80"))

            self._del_fmt = QtGui.QTextCharFormat()
            self._del_fmt.setForeground(QtGui.QColor("#f87171"))

            self._hunk_fmt = QtGui.QTextCharFormat()
            self._hunk_fmt.setForeground(QtGui.QColor("#38bdf8"))
            self._hunk_fmt.setFontWeight(QtGui.QFont.Weight.Bold)

        def highlightBlock(self, text: str) -> None:  # noqa: N802
            if text.startswith("+++") or text.startswith("---") or text.startswith("@@"):
                self.setFormat(0, len(text), self._hunk_fmt)
            elif text.startswith("+"):
                self.setFormat(0, len(text), self._add_fmt)
            elif text.startswith("-"):
                self.setFormat(0, len(text), self._del_fmt)

    return _UnifiedDiffHighlighter(document)
