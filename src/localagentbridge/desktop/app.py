"""Optional PySide6 desktop entry point (requires `pip install .[desktop]`)."""

from __future__ import annotations

from localagentbridge.desktop.presenter import DesktopPresenter
from localagentbridge.domain.entities import ResourceSnapshot
from localagentbridge.domain.enums import ProviderStatus
from localagentbridge.domain.errors import LABError


def launch_desktop(presenter: DesktopPresenter | None = None) -> int:
    """Launch minimal PySide6 Status/Tasks/Approvals window if PySide6 is installed."""
    try:
        from PySide6.QtWidgets import (  # type: ignore[import-not-found]
            QApplication,
            QHBoxLayout,
            QInputDialog,
            QLabel,
            QListWidget,
            QMainWindow,
            QMessageBox,
            QPushButton,
            QTabWidget,
            QTextEdit,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is not installed. Install optional desktop extras: pip install '.[desktop]'"
        ) from exc

    app = QApplication([])
    window = QMainWindow()
    window.setWindowTitle("LocalAgentBridge Console")
    window.resize(900, 620)

    tabs = QTabWidget()

    # Tab 1: Status
    status_tab = QWidget()
    status_layout = QVBoxLayout(status_tab)
    if presenter is not None:
        sv = presenter.status_view(
            provider_status=ProviderStatus.UNAVAILABLE,
            resources=ResourceSnapshot(),
        )
        status_text = (
            f"Provider status: {sv.provider_status}\n"
            f"RAM free (MB): {sv.ram_free_mb}\n"
            f"VRAM free (MB): {sv.vram_free_mb}\n"
            f"Recent tasks: {sv.recent_task_count}"
        )
    else:
        status_text = "LocalAgentBridge — Desktop console ready (no presenter bound)."
    status_layout.addWidget(QLabel(status_text))
    tabs.addTab(status_tab, "Status")

    # Tab 2: Tasks
    tasks_tab = QWidget()
    tasks_layout = QVBoxLayout(tasks_tab)
    task_list = QListWidget()
    if presenter is not None:
        for t in presenter.recent_tasks():
            task_list.addItem(f"{t.task_id} [{t.status.value}] {t.prompt[:60]}")
    tasks_layout.addWidget(task_list)
    tabs.addTab(tasks_tab, "Tasks")

    # Tab 3: Approvals & Diff
    approvals_tab = QWidget()
    app_layout = QVBoxLayout(approvals_tab)
    prop_list = QListWidget()
    diff_view = QTextEdit()
    diff_view.setReadOnly(True)
    btn_row = QHBoxLayout()
    approve_btn = QPushButton("Approve")
    reject_btn = QPushButton("Reject")
    btn_row.addWidget(approve_btn)
    btn_row.addWidget(reject_btn)
    app_layout.addWidget(prop_list)
    app_layout.addWidget(diff_view)
    app_layout.addLayout(btn_row)

    if presenter is not None:
        proposals = presenter.list_proposals()
        for rec in proposals:
            prop_list.addItem(f"{rec.task_id} ({rec.status.value}) {rec.patch_sha256[:12]}")

        def _on_select() -> None:
            row = prop_list.currentRow()
            if 0 <= row < len(proposals):
                rec = proposals[row]
                diff_view.setPlainText(
                    f"Task: {rec.task_id}\nStatus: {rec.status.value}\n"
                    f"SHA-256: {rec.patch_sha256}\nPhrase: {rec.confirmation_phrase}\n\n"
                    f"{rec.unified_diff}"
                )

        def _on_approve() -> None:
            row = prop_list.currentRow()
            if 0 <= row < len(proposals):
                rec = proposals[row]
                phrase, ok = QInputDialog.getText(
                    window,
                    "Confirm Approval",
                    f"Type {rec.confirmation_phrase} to approve:",
                )
                if ok:
                    try:
                        presenter.approve_proposal(
                            rec.task_id,
                            patch_sha256=rec.patch_sha256,
                            confirmation_input=phrase,
                        )
                        QMessageBox.information(window, "Approved", f"Approved {rec.task_id}")
                    except LABError as err:
                        QMessageBox.warning(window, "Error", err.message)

        def _on_reject() -> None:
            row = prop_list.currentRow()
            if 0 <= row < len(proposals):
                rec = proposals[row]
                presenter.reject_proposal(rec.task_id)
                QMessageBox.information(window, "Rejected", f"Rejected {rec.task_id}")

        prop_list.currentRowChanged.connect(lambda _idx: _on_select())
        approve_btn.clicked.connect(_on_approve)
        reject_btn.clicked.connect(_on_reject)

    tabs.addTab(approvals_tab, "Approvals & Diff")
    window.setCentralWidget(tabs)
    window.show()
    return int(app.exec())
