from __future__ import annotations

import io
import json
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from localagentbridge.cli.app import main
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import ProviderError
from localagentbridge.infrastructure.providers.http_transport import (
    HttpResponse,
    UrllibHttpTransport,
    decode_json_response,
)
from localagentbridge.infrastructure.providers.ollama_cli import pull_ollama_model_cli


class _FakeResp:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_urllib_http_transport_success_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = UrllibHttpTransport()

    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda req, timeout=10.0: _FakeResp(200, b'{"ok": true}'),
    )
    resp = transport.request("POST", "http://127.0.0.1:11434/api/chat", json_body={"a": 1})
    assert resp.status_code == 200
    assert decode_json_response(resp, provider="ollama") == {"ok": True}

    def _raise_http(req: Any, timeout: float = 10.0) -> Any:
        raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", Message(), io.BytesIO())

    monkeypatch.setattr("urllib.request.urlopen", _raise_http)
    with pytest.raises(ProviderError) as exc_http:
        transport.request("GET", "http://127.0.0.1:11434/api/version")
    assert exc_http.value.code == ErrorCode.HTTP_ERROR
    assert exc_http.value.retryable is True

    def _raise_timeout(req: Any, timeout: float = 10.0) -> Any:
        raise urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr("urllib.request.urlopen", _raise_timeout)
    with pytest.raises(ProviderError) as exc_to:
        transport.request("GET", "http://127.0.0.1:11434/api/version")
    assert exc_to.value.code == ErrorCode.TIMEOUT

    def _raise_conn(req: Any, timeout: float = 10.0) -> Any:
        raise urllib.error.URLError("refused")

    monkeypatch.setattr("urllib.request.urlopen", _raise_conn)
    with pytest.raises(ProviderError) as exc_conn:
        transport.request("GET", "http://127.0.0.1:11434/api/version")
    assert exc_conn.value.code == ErrorCode.CONNECTION_ERROR

    with pytest.raises(ProviderError) as exc_bad_json:
        decode_json_response(HttpResponse(200, b"not-json"), provider="ollama")
    assert exc_bad_json.value.code == ErrorCode.INVALID_RESPONSE

    with pytest.raises(ProviderError) as exc_non_dict:
        decode_json_response(HttpResponse(200, b"[1, 2]"), provider="ollama")
    assert exc_non_dict.value.code == ErrorCode.INVALID_RESPONSE


def test_pull_ollama_model_cli_confirmation_and_mock_pull() -> None:
    with pytest.raises(ProviderError) as exc_unconfirmed:
        pull_ollama_model_cli("http://127.0.0.1:11434", "qwen3:8b", confirmed=False)
    assert exc_unconfirmed.value.code == ErrorCode.PERMISSION_DENIED

    with pytest.raises(ProviderError) as exc_empty:
        pull_ollama_model_cli("http://127.0.0.1:11434", "   ", confirmed=True)
    assert exc_empty.value.code == ErrorCode.INVALID_RESPONSE

    class _PullTransport:
        def request(
            self,
            method: str,
            url: str,
            *,
            json_body: dict[str, Any] | None = None,
            timeout_seconds: float = 10.0,
        ) -> HttpResponse:
            assert url.endswith("/api/pull")
            assert json_body == {"name": "qwen3:8b", "stream": False}
            return HttpResponse(200, json.dumps({"status": "success"}).encode("utf-8"))

    res = pull_ollama_model_cli(
        "http://127.0.0.1:11434",
        "qwen3:8b",
        confirmed=True,
        transport=_PullTransport(),
    )
    assert res["status"] == "success"


def test_cli_config_validate_and_vault_index(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = tmp_path / "config.toml"
    cfg.write_text('egress_mode = "summary"\n', encoding="utf-8")
    assert main(["--config", str(cfg), "config", "validate"]) == 0
    cfg_out = json.loads(capsys.readouterr().out)
    assert cfg_out["valid"] is True
    assert cfg_out["egress_mode"] == "summary"

    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "Guide.md").write_text(
        "---\ntitle: Lab Guide\n---\nFTS5 indexing works.\n", encoding="utf-8"
    )
    db_path = tmp_path / "lab.db"

    assert main(["--db-path", str(db_path), "vault", "register", "v1", str(vault)]) == 0
    _ = capsys.readouterr()

    assert main(["--db-path", str(db_path), "vault", "index", "v1"]) == 0
    idx_out = json.loads(capsys.readouterr().out)
    assert idx_out["notes_indexed"] == 1

    assert main(["--db-path", str(db_path), "vault", "search", "v1", "FTS5"]) == 0
    s_out = json.loads(capsys.readouterr().out)
    assert len(s_out["results"]) == 1
    assert s_out["results"][0]["title"] == "Lab Guide"
