"""PySide6 desktop console for LocalAgentBridge (Sprint 7, ADR-008)."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any, cast

from localagentbridge import __version__
from localagentbridge.config.settings import default_config_path
from localagentbridge.desktop.diff_highlighter import attach_diff_highlighter
from localagentbridge.desktop.presenter import DesktopPresenter, DesktopTargetItem
from localagentbridge.desktop.theme import APP_STYLESHEET, create_lab_icon
from localagentbridge.desktop.workers import TaskRunController
from localagentbridge.domain.enums import TaskCategory
from localagentbridge.domain.errors import LABError


def _require_qt() -> Any:
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is not installed. Install optional desktop extras: pip install '.[desktop]'"
        ) from exc
    return QtCore, QtWidgets


def create_desktop_window(
    presenter: DesktopPresenter,
    *,
    prompt_fn: Callable[[str, str], tuple[str, bool]] | None = None,
) -> Any:
    """Construct the main LocalAgentBridge QMainWindow without entering app.exec()."""
    QtCore, QtWidgets = _require_qt()

    class _LabWindow(QtWidgets.QMainWindow):  # type: ignore[name-defined, misc]
        def __init__(self, controller: TaskRunController) -> None:
            super().__init__()
            self._controller = controller

        def closeEvent(self, event: Any) -> None:  # noqa: N802
            self._controller.shutdown()
            super().closeEvent(event)

    controller = TaskRunController()
    window = _LabWindow(controller)
    window.setWindowTitle(f"LocalAgentBridge v{__version__}")
    window.setWindowIcon(create_lab_icon())
    window.resize(1120, 720)
    window.setStyleSheet(APP_STYLESHEET)

    root = QtWidgets.QWidget()
    root_layout = QtWidgets.QHBoxLayout(root)
    root_layout.setContentsMargins(0, 0, 0, 0)
    root_layout.setSpacing(0)

    # Sidebar
    sidebar = QtWidgets.QWidget()
    sidebar.setObjectName("Sidebar")
    sidebar.setFixedWidth(220)
    sb_layout = QtWidgets.QVBoxLayout(sidebar)
    sb_layout.setContentsMargins(12, 18, 12, 12)

    title_lbl = QtWidgets.QLabel("LocalAgentBridge")
    title_lbl.setObjectName("AppTitle")
    sub_lbl = QtWidgets.QLabel(f"v{__version__} · Local-first")
    sub_lbl.setObjectName("AppSubTitle")
    sb_layout.addWidget(title_lbl)
    sb_layout.addWidget(sub_lbl)
    sb_layout.addSpacing(14)

    nav = QtWidgets.QListWidget()
    nav.setObjectName("NavList")
    for label in (
        "Genel Durum",
        "Yerel AI & Obsidian",
        "Görev Geçmişi",
        "Yama Onayı",
        "Ayarlar & MCP",
    ):
        nav.addItem(label)
    sb_layout.addWidget(nav)
    sb_layout.addStretch()

    stack = QtWidgets.QStackedWidget()
    root_layout.addWidget(sidebar)
    root_layout.addWidget(stack, 1)

    # --- Page 0: Status ---
    page_status = QtWidgets.QWidget()
    st_layout = QtWidgets.QVBoxLayout(page_status)
    st_layout.setContentsMargins(24, 24, 24, 24)
    st_header = QtWidgets.QHBoxLayout()
    st_title = QtWidgets.QLabel("Sistem ve Sağlayıcı Durumu")
    st_title.setStyleSheet("font-size: 18px; font-weight: 700;")
    refresh_btn = QtWidgets.QPushButton("Durumu Yenile")
    st_header.addWidget(st_title)
    st_header.addStretch()
    st_header.addWidget(refresh_btn)
    st_layout.addLayout(st_header)

    cards_row = QtWidgets.QHBoxLayout()
    status_cards: dict[str, Any] = {}
    for key, card_title in (
        ("provider", "Sağlayıcı"),
        ("ram", "Boş RAM (MB)"),
        ("targets", "Kayıtlı Klasör / Vault"),
        ("tasks", "Son Görevler"),
    ):
        card = QtWidgets.QFrame()
        card.setProperty("class", "Card")
        c_lay = QtWidgets.QVBoxLayout(card)
        lbl_t = QtWidgets.QLabel(card_title)
        lbl_t.setProperty("class", "CardTitle")
        lbl_v = QtWidgets.QLabel("-")
        lbl_v.setProperty("class", "CardValue")
        c_lay.addWidget(lbl_t)
        c_lay.addWidget(lbl_v)
        cards_row.addWidget(card)
        status_cards[key] = lbl_v
    st_layout.addLayout(cards_row)

    cli_commands = (
        "lab workspace register projem C:\\yol\\proje\n"
        "lab vault register notlarim C:\\yol\\obsidian-vault\n"
        "lab vault index notlarim\n"
        "lab models pull qwen3:8b"
    )
    cli_hint = QtWidgets.QTextEdit()
    cli_hint.setReadOnly(True)
    cli_hint.setFixedHeight(170)
    cli_hint.setPlainText(
        "Güvenlik kuralı gereği klasör ve Obsidian Vault kaydı CLI üzerinden yapılır:\n\n"
        f"{cli_commands}\n\n"
        f"Varsayılan egress politikası: {presenter.config.egress_mode} | "
        f"Salt-okunur: {presenter.config.workspace_read_only}"
    )
    copy_cli_btn = QtWidgets.QPushButton("CLI Komutlarını Kopyala")
    copy_cli_btn.setProperty("class", "Secondary")
    st_layout.addWidget(QtWidgets.QLabel("Hızlı CLI Komutları & Güvenlik Özeti"))
    st_layout.addWidget(cli_hint)
    st_layout.addWidget(copy_cli_btn, alignment=QtCore.Qt.AlignmentFlag.AlignLeft)
    st_layout.addStretch()
    stack.addWidget(page_status)

    # --- Page 1: Local AI & Obsidian ---
    page_ai = QtWidgets.QWidget()
    ai_layout = QtWidgets.QVBoxLayout(page_ai)
    ai_layout.setContentsMargins(24, 24, 24, 24)
    ai_layout.addWidget(QtWidgets.QLabel("Kayıtlı Workspace veya Obsidian Vault Seçin"))

    target_row = QtWidgets.QHBoxLayout()
    target_combo = QtWidgets.QComboBox()
    model_combo = QtWidgets.QComboBox()
    category_combo = QtWidgets.QComboBox()
    category_combo.addItem("Soru / Analiz (LOCAL_READ_ONLY)", TaskCategory.LOCAL_READ_ONLY.value)
    category_combo.addItem(
        "Yama Önerisi (LOCAL_PROPOSE_CHANGE)", TaskCategory.LOCAL_PROPOSE_CHANGE.value
    )
    inspect_btn = QtWidgets.QPushButton("Listele")
    inspect_btn.setProperty("class", "Secondary")
    target_row.addWidget(target_combo, 2)
    target_row.addWidget(model_combo, 1)
    target_row.addWidget(category_combo, 1)
    target_row.addWidget(inspect_btn)
    ai_layout.addLayout(target_row)

    split = QtWidgets.QHBoxLayout()
    files_list = QtWidgets.QListWidget()
    right_col = QtWidgets.QVBoxLayout()
    prompt_input = QtWidgets.QLineEdit()
    prompt_input.setPlaceholderText("Yerel modele veya Obsidian notlarına sorunuzu yazın...")
    run_row = QtWidgets.QHBoxLayout()
    run_btn = QtWidgets.QPushButton("Yerel Modelde Çalıştır")
    cancel_btn = QtWidgets.QPushButton("İptal")
    cancel_btn.setProperty("class", "Danger")
    cancel_btn.setEnabled(False)
    ai_state_lbl = QtWidgets.QLabel("Hazır")
    ai_state_lbl.setStyleSheet("color: #94a3b8;")
    run_row.addWidget(run_btn)
    run_row.addWidget(cancel_btn)
    run_row.addWidget(ai_state_lbl)
    run_row.addStretch()

    ai_output = QtWidgets.QTextEdit()
    ai_output.setReadOnly(True)
    right_col.addWidget(prompt_input)
    right_col.addLayout(run_row)
    right_col.addWidget(ai_output, 1)

    split.addWidget(files_list, 1)
    split.addLayout(right_col, 2)
    ai_layout.addLayout(split, 1)
    stack.addWidget(page_ai)

    # --- Page 2: Task History & FTS5 Search ---
    page_tasks = QtWidgets.QWidget()
    tk_layout = QtWidgets.QVBoxLayout(page_tasks)
    tk_layout.setContentsMargins(24, 24, 24, 24)
    search_row = QtWidgets.QHBoxLayout()
    search_box = QtWidgets.QLineEdit()
    search_box.setPlaceholderText("Görev geçmişinde ara (SQLite FTS5)...")
    search_btn = QtWidgets.QPushButton("Ara")
    search_row.addWidget(search_box, 1)
    search_row.addWidget(search_btn)
    tk_layout.addLayout(search_row)

    task_list = QtWidgets.QListWidget()
    task_detail = QtWidgets.QTextEdit()
    task_detail.setReadOnly(True)
    tk_layout.addWidget(task_list, 1)
    tk_layout.addWidget(task_detail, 1)
    stack.addWidget(page_tasks)

    # --- Page 3: Approvals & Diff ---
    page_approvals = QtWidgets.QWidget()
    ap_layout = QtWidgets.QVBoxLayout(page_approvals)
    ap_layout.setContentsMargins(24, 24, 24, 24)
    ap_layout.addWidget(QtWidgets.QLabel("Bekleyen ve Geçmiş Yama Önerileri (ADR-004)"))
    prop_list = QtWidgets.QListWidget()
    diff_view = QtWidgets.QTextEdit()
    diff_view.setReadOnly(True)
    diff_view.setStyleSheet(
        'font-family: "Cascadia Mono", Consolas, monospace; background-color: #0b1220;'
    )
    diff_highlighter = attach_diff_highlighter(diff_view.document())
    ap_btns = QtWidgets.QHBoxLayout()
    approve_btn = QtWidgets.QPushButton("Onayla (Approve)")
    approve_btn.setProperty("class", "Success")
    reject_btn = QtWidgets.QPushButton("Reddet (Reject)")
    reject_btn.setProperty("class", "Danger")
    apply_btn = QtWidgets.QPushButton("Değişikliği Uygula (Apply)")
    ap_btns.addWidget(approve_btn)
    ap_btns.addWidget(reject_btn)
    ap_btns.addWidget(apply_btn)
    ap_layout.addWidget(prop_list, 1)
    ap_layout.addWidget(diff_view, 2)
    ap_layout.addLayout(ap_btns)
    stack.addWidget(page_approvals)

    # --- Page 4: Settings & Host MCP ---
    page_settings = QtWidgets.QWidget()
    set_layout = QtWidgets.QVBoxLayout(page_settings)
    set_layout.setContentsMargins(24, 24, 24, 24)
    set_layout.addWidget(QtWidgets.QLabel("Yapılandırma ve Antigravity / Codex MCP Bağlantısı"))
    mcp_snippet = json.dumps(
        {
            "mcpServers": {
                "localagentbridge": {
                    "command": "lab",
                    "args": ["mcp-serve"],
                }
            }
        },
        indent=2,
        ensure_ascii=False,
    )
    cfg_box = QtWidgets.QTextEdit()
    cfg_box.setReadOnly(True)
    cfg_box.setPlainText(
        json.dumps(
            {
                "config_path": str(default_config_path()),
                "provider": presenter.config.provider,
                "ollama_base_url": presenter.config.ollama_base_url,
                "default_model": presenter.config.default_model,
                "egress_mode": presenter.config.egress_mode,
                "retention_staging_days": presenter.config.retention_staging_days,
                "retention_history_days": presenter.config.retention_history_days,
                "mcp_command": ["lab", "mcp-serve"],
            },
            indent=2,
            ensure_ascii=False,
        )
        + f"\n\n--- Antigravity mcp_config.json ---\n{mcp_snippet}"
    )
    copy_mcp_btn = QtWidgets.QPushButton("MCP Config Kopyala")
    copy_mcp_btn.setProperty("class", "Secondary")
    set_layout.addWidget(cfg_box)
    set_layout.addWidget(copy_mcp_btn, alignment=QtCore.Qt.AlignmentFlag.AlignLeft)
    stack.addWidget(page_settings)

    # State holders
    targets_cache: list[DesktopTargetItem] = []
    tasks_cache: list[Any] = []
    proposals_cache: list[Any] = []

    def _copy_text(text: str, label: Any) -> None:
        cb = QtWidgets.QApplication.clipboard()
        if cb is not None:
            cb.setText(text)
            label.setText("Panoya kopyalandı")

    def _ask_phrase(title: str, label: str) -> tuple[str, bool]:
        if prompt_fn is not None:
            return prompt_fn(title, label)
        res_text, ok = QtWidgets.QInputDialog.getText(window, title, label)
        return str(res_text), bool(ok)

    def _refresh_status() -> None:
        sv = presenter.status_view()
        status_cards["provider"].setText(f"{sv.provider_name}: {sv.provider_status}")
        status_cards["ram"].setText(str(sv.ram_free_mb))
        status_cards["targets"].setText(f"{sv.workspace_count} WS / {sv.vault_count} Vault")
        status_cards["tasks"].setText(str(sv.recent_task_count))

    def _refresh_targets() -> None:
        targets_cache.clear()
        target_combo.clear()
        targets_cache.extend(presenter.list_targets())
        for item in targets_cache:
            target_combo.addItem(f"[{item.kind}] {item.target_id} — {item.record.root_path}")
        model_combo.clear()
        for model_id in presenter.list_models():
            model_combo.addItem(model_id)

    def _on_inspect_target() -> None:
        idx = target_combo.currentIndex()
        files_list.clear()
        if 0 <= idx < len(targets_cache):
            t = targets_cache[idx]
            try:
                for line in presenter.inspect_target(t.target_id, t.kind):
                    files_list.addItem(line)
            except LABError as err:
                files_list.addItem(f"Hata: {err.message}")

    def _on_run_ai() -> None:
        idx = target_combo.currentIndex()
        prompt = prompt_input.text().strip()
        if not prompt:
            ai_output.setPlainText("Lütfen bir soru veya görev yazın.")
            return
        if not (0 <= idx < len(targets_cache)):
            ai_output.setPlainText(
                "Kayıtlı workspace/vault yok. Önce CLI ile `lab workspace register` çalıştırın."
            )
            return
        if controller.is_running:
            return

        t = targets_cache[idx]
        selected_model = model_combo.currentText() or None
        cat_val = str(category_combo.currentData() or TaskCategory.LOCAL_READ_ONLY.value)
        cat_hint = TaskCategory(cat_val)

        run_btn.setEnabled(False)
        cancel_btn.setEnabled(True)
        ai_state_lbl.setText("Yerel model çalışıyor...")

        def _work(cancel_ev: Any) -> Any:
            return presenter.run_local_task(
                target_id=t.target_id,
                kind=t.kind,
                prompt=prompt,
                model=selected_model,
                category_hint=cat_hint,
                cancel_event=cancel_ev,
            )

        def _on_result(rec: Any) -> None:
            body = rec.result_text or rec.error_detail or "(Yerel model çalıştırılmadı)"
            ai_output.setPlainText(
                f"Görev ID: {rec.task_id}\n"
                f"Durum: {rec.status.value}\n"
                f"Kategori: {rec.decision.category.value}\n"
                f"Gerekçe: {', '.join(rec.decision.reason_codes)}\n\n"
                f"{body}"
            )
            _refresh_tasks()
            _refresh_proposals()
            _refresh_status()

        def _on_error(err_msg: str) -> None:
            ai_output.setPlainText(f"Çalıştırma hatası: {err_msg}")

        def _on_finished() -> None:
            run_btn.setEnabled(True)
            cancel_btn.setEnabled(False)
            ai_state_lbl.setText("Hazır")

        controller.start(
            _work,
            on_result=_on_result,
            on_error=_on_error,
            on_finished=_on_finished,
        )

    def _refresh_tasks() -> None:
        tasks_cache.clear()
        task_list.clear()
        tasks_cache.extend(presenter.search_tasks(search_box.text()))
        for t in tasks_cache:
            task_list.addItem(
                f"{t.task_id} | {t.status.value} | {t.decision.category.value} | {t.prompt[:60]}"
            )

    def _on_task_selected(row: int) -> None:
        if 0 <= row < len(tasks_cache):
            t = tasks_cache[row]
            task_detail.setPlainText(
                f"Görev: {t.task_id}\nWorkspace: {t.workspace_id}\n"
                f"Durum: {t.status.value}\nKategori: {t.decision.category.value}\n"
                f"Gerekçeler: {', '.join(t.decision.reason_codes)}\n\n"
                f"Sonuç:\n{t.result_text or t.error_detail or '-'}"
            )

    def _refresh_proposals() -> None:
        proposals_cache.clear()
        prop_list.clear()
        proposals_cache.extend(presenter.list_proposals())
        for rec in proposals_cache:
            prop_list.addItem(f"{rec.task_id} | {rec.status.value} | {rec.patch_sha256[:12]}")

    def _on_proposal_selected(row: int) -> None:
        if 0 <= row < len(proposals_cache):
            rec = proposals_cache[row]
            files_info = "\n".join(
                f"  - [{f.risk_class.value}] {f.relative_path}" for f in rec.files
            )
            diff_view.setPlainText(
                f"Task: {rec.task_id}\nStatus: {rec.status.value}\n"
                f"SHA-256: {rec.patch_sha256}\nOnay Cümlesi: {rec.confirmation_phrase}\n"
                f"Dosyalar:\n{files_info}\n\n{rec.unified_diff}"
            )

    def _on_approve() -> None:
        row = prop_list.currentRow()
        if not (0 <= row < len(proposals_cache)):
            return
        rec = proposals_cache[row]
        phrase, ok = _ask_phrase(
            "Yama Onayı",
            f"Onaylamak için '{rec.confirmation_phrase}' yazın:",
        )
        if not ok:
            return
        try:
            presenter.approve_proposal(
                rec.task_id,
                patch_sha256=rec.patch_sha256,
                confirmation_input=phrase,
            )
            _refresh_proposals()
            if 0 <= row < prop_list.count():
                prop_list.setCurrentRow(row)
                _on_proposal_selected(row)
        except LABError as err:
            diff_view.setPlainText(f"Onay hatası: {err.message}")

    def _on_reject() -> None:
        row = prop_list.currentRow()
        if 0 <= row < len(proposals_cache):
            presenter.reject_proposal(proposals_cache[row].task_id)
            _refresh_proposals()
            if 0 <= row < prop_list.count():
                prop_list.setCurrentRow(row)
                _on_proposal_selected(row)

    def _on_apply() -> None:
        row = prop_list.currentRow()
        if not (0 <= row < len(proposals_cache)):
            return
        try:
            consumed, backups = presenter.apply_proposal(proposals_cache[row].task_id)
            _refresh_proposals()
            if 0 <= row < prop_list.count():
                prop_list.setCurrentRow(row)
            diff_view.setPlainText(
                f"Uygulandı: {consumed.task_id} ({consumed.status.value})\n"
                f"Yedekler: {', '.join(str(b) for b in backups) or 'yok'}"
            )
        except (LABError, ValueError) as err:
            diff_view.setPlainText(f"Uygulama hatası: {err}")

    nav.currentRowChanged.connect(stack.setCurrentIndex)
    refresh_btn.clicked.connect(_refresh_status)
    copy_cli_btn.clicked.connect(lambda: _copy_text(cli_commands, ai_state_lbl))
    copy_mcp_btn.clicked.connect(lambda: _copy_text(mcp_snippet, ai_state_lbl))
    inspect_btn.clicked.connect(_on_inspect_target)
    run_btn.clicked.connect(_on_run_ai)
    cancel_btn.clicked.connect(controller.cancel)
    search_btn.clicked.connect(_refresh_tasks)
    task_list.currentRowChanged.connect(_on_task_selected)
    prop_list.currentRowChanged.connect(_on_proposal_selected)
    approve_btn.clicked.connect(_on_approve)
    reject_btn.clicked.connect(_on_reject)
    apply_btn.clicked.connect(_on_apply)

    nav.setCurrentRow(0)
    _refresh_status()
    _refresh_targets()
    _refresh_tasks()
    _refresh_proposals()

    window.setCentralWidget(root)
    cast(Any, window)._lab_widgets = {
        "nav": nav,
        "stack": stack,
        "target_combo": target_combo,
        "model_combo": model_combo,
        "category_combo": category_combo,
        "files_list": files_list,
        "prompt_input": prompt_input,
        "run_btn": run_btn,
        "cancel_btn": cancel_btn,
        "ai_state_lbl": ai_state_lbl,
        "ai_output": ai_output,
        "search_box": search_box,
        "search_btn": search_btn,
        "task_list": task_list,
        "prop_list": prop_list,
        "diff_view": diff_view,
        "diff_highlighter": diff_highlighter,
        "approve_btn": approve_btn,
        "reject_btn": reject_btn,
        "apply_btn": apply_btn,
        "copy_cli_btn": copy_cli_btn,
        "copy_mcp_btn": copy_mcp_btn,
        "controller": controller,
    }
    return window


def launch_desktop(presenter: DesktopPresenter | None = None) -> int:
    """Launch the PySide6 desktop window and enter the Qt event loop."""
    _, QtWidgets = _require_qt()
    if presenter is None:
        from localagentbridge.application.approval_service import ApprovalService
        from localagentbridge.application.task_service import TaskService

        presenter = DesktopPresenter(
            task_service=TaskService(),
            approval_service=ApprovalService(),
        )

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    window = create_desktop_window(presenter)
    window.show()
    return int(app.exec())
