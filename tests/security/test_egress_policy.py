from __future__ import annotations

import pytest

from localagentbridge.application.egress_service import EgressService
from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import FileRiskClass
from localagentbridge.domain.errors import PolicyViolationError


def test_default_egress_is_metadata() -> None:
    ws = WorkspaceRecord(workspace_id="w1", root_path="C:\\ws")
    assert ws.egress_mode == "metadata"

    svc = EgressService()
    envelope = svc.filter_metadata(
        {"file_count": 3, "content": "SECRET_FILE_BODY", "excerpt": "LEAK"}
    )
    assert envelope.egress_mode == "metadata"
    assert "content" not in envelope.payload
    assert "excerpt" not in envelope.payload


def test_excerpts_require_workspace_opt_in() -> None:
    ws_default = WorkspaceRecord(workspace_id="w1", root_path="C:\\ws", egress_mode="metadata")
    svc = EgressService()
    with pytest.raises(PolicyViolationError):
        svc.filter_excerpt(ws_default, "raw file text")

    ws_opt_in = WorkspaceRecord(workspace_id="w1", root_path="C:\\ws", egress_mode="excerpts")
    with pytest.raises(PolicyViolationError):
        svc.filter_excerpt(ws_opt_in, "secret", risk_class=FileRiskClass.R3)


def test_excerpt_size_cap_enforced() -> None:
    ws = WorkspaceRecord(workspace_id="w1", root_path="C:\\ws", egress_mode="excerpts")
    svc = EgressService(excerpt_cap_bytes=4096)
    huge_text = "A" * 10000
    env = svc.filter_excerpt(ws, huge_text)
    assert len(env.payload["excerpt"].encode("utf-8")) <= 4096


def test_no_secret_patterns_in_host_responses() -> None:
    ws = WorkspaceRecord(workspace_id="w1", root_path="C:\\ws", egress_mode="excerpts")
    svc = EgressService()
    leaky = "api_key=supersecretvalue123 and token=ghp_1234567890123456789012345"
    env = svc.filter_excerpt(ws, leaky)
    text = env.payload["excerpt"]
    assert "supersecretvalue123" not in text
    assert "ghp_1234567890123456789012345" not in text
    assert "[REDACTED]" in text
