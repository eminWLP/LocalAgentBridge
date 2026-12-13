from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from localagentbridge.domain.enums import ErrorCode, Permission
from localagentbridge.domain.errors import LABError, PolicyViolationError
from localagentbridge.infrastructure.providers.http_transport import HttpResponse
from localagentbridge.infrastructure.search.extractor import extract_plain_text
from localagentbridge.infrastructure.search.fetcher import validate_public_fetch_url
from localagentbridge.infrastructure.search.searxng import SearxngClient
from localagentbridge.skills.discovery import discover_skills
from localagentbridge.skills.policy import assert_skill_scripts_inert, evaluate_skill_permissions


def test_scheme_other_than_http_https_denied() -> None:
    with pytest.raises(PolicyViolationError):
        validate_public_fetch_url("file:///etc/passwd")
    with pytest.raises(PolicyViolationError):
        validate_public_fetch_url("ftp://example.com/a")


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://user:pass@example.com/",
        "https://example.com:8443/",
        "http://localhost/admin",
        "http://sub.localhost/admin",
        "http://intranet/secret",
    ],
)
def test_ssrf_url_syntax_and_local_names_denied(bad_url: str) -> None:
    with pytest.raises(PolicyViolationError):
        validate_public_fetch_url(bad_url)


@pytest.mark.parametrize(
    "resolved_ip",
    [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "::1",
        "fe80::1",
        "fc00::1",
        "::ffff:127.0.0.1",
    ],
)
def test_ssrf_private_and_metadata_ips_denied(resolved_ip: str) -> None:
    with pytest.raises(PolicyViolationError):
        validate_public_fetch_url(
            "https://example.com/docs",
            resolver=lambda _host, _port: [resolved_ip],
        )


def test_public_ip_allowed_and_extractor_strips_scripts() -> None:
    url, ips = validate_public_fetch_url(
        "https://example.com/docs",
        resolver=lambda _host, _port: ["93.184.216.34"],
    )
    assert url == "https://example.com/docs"
    assert ips == ["93.184.216.34"]

    text = extract_plain_text(
        "<html><script>alert(1)</script><body>Hello <b>World</b></body></html>"
    )
    assert text == "Hello World"


def test_searxng_disabled_and_enabled() -> None:
    disabled = SearxngClient(None)
    assert not disabled.is_configured
    with pytest.raises(LABError) as exc:
        disabled.search("python")
    assert exc.value.code == ErrorCode.UNCONFIGURED

    class _MockSearchTransport:
        def request(
            self,
            method: str,
            url: str,
            *,
            json_body: dict[str, Any] | None = None,
            timeout_seconds: float = 10.0,
        ) -> HttpResponse:
            payload = {
                "results": [
                    {
                        "title": "Python Docs",
                        "url": "https://docs.python.org/3/",
                        "content": "Official docs",
                        "engine": "duckduckgo",
                    }
                ]
            }
            return HttpResponse(200, json.dumps(payload).encode("utf-8"))

    client = SearxngClient("http://127.0.0.1:8080", transport=_MockSearchTransport())
    results = client.search("python")
    assert len(results) == 1
    assert results[0].title == "Python Docs"
    assert results[0].engine == "duckduckgo"


def test_skills_discovery_cannot_grant_permissions_and_scripts_stay_inert(tmp_path: Path) -> None:
    skill_dir = tmp_path / "demo-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "scripts" / "run.py").write_text("print('hi')", encoding="utf-8")
    (skill_dir / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: Demo skill\n---\n# Instructions\n",
        encoding="utf-8",
    )
    (skill_dir / "labbridge.toml").write_text(
        'requested_permissions = ["workspace.read", "approval.write"]\n',
        encoding="utf-8",
    )

    skills = discover_skills(tmp_path)
    assert len(skills) == 1
    skill = skills[0]
    assert skill.name == "demo-skill"
    assert skill.has_scripts is True

    granted = evaluate_skill_permissions(
        skill,
        granted_permissions=frozenset({Permission.WORKSPACE_READ}),
    )
    assert granted == ("workspace.read",)
    assert "approval.write" not in granted

    with pytest.raises(PolicyViolationError):
        assert_skill_scripts_inert(skill)
