from __future__ import annotations

from pathlib import Path

import pytest

from localagentbridge.config.settings import default_config, load_config
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError


def test_load_config_returns_defaults_when_missing(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "missing.toml")
    assert cfg == default_config()


def test_load_config_parses_valid_toml_and_clamps_expiry(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        "\n".join(
            [
                'provider = "ollama"',
                'default_model = "qwen3:8b"',
                'egress_mode = "summary"',
                "approval_expiry_minutes = 120",
                "web_search_enabled = true",
                'searxng_base_url = "http://127.0.0.1:8080/"',
            ]
        ),
        encoding="utf-8",
    )
    cfg = load_config(cfg_file)
    assert cfg.default_model == "qwen3:8b"
    assert cfg.egress_mode == "summary"
    assert cfg.approval_expiry_minutes == 60
    assert cfg.web_search_enabled is True
    assert cfg.searxng_base_url == "http://127.0.0.1:8080"


def test_load_config_refuses_non_loopback_and_insecure_searxng(tmp_path: Path) -> None:
    bad_ollama = tmp_path / "bad_ollama.toml"
    bad_ollama.write_text('ollama_base_url = "http://192.168.1.10:11434"\n', encoding="utf-8")
    with pytest.raises(LABError) as exc:
        load_config(bad_ollama)
    assert exc.value.code == ErrorCode.ENDPOINT_REFUSED

    bad_sx = tmp_path / "bad_sx.toml"
    bad_sx.write_text(
        'searxng_base_url = "http://search.example.com"\nallow_public_searxng = true\n',
        encoding="utf-8",
    )
    with pytest.raises(LABError) as exc2:
        load_config(bad_sx)
    assert exc2.value.code == ErrorCode.ENDPOINT_REFUSED
