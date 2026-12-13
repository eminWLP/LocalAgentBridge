import pytest

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import ProviderError
from localagentbridge.infrastructure.providers.endpoint_policy import validate_provider_endpoint
from localagentbridge.infrastructure.providers.ollama import OllamaProvider


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/pull"),
        ("POST", "/api/push"),
        ("POST", "/api/create"),
        ("POST", "/api/copy"),
        ("DELETE", "/api/delete"),
        ("GET", "/api/pull"),
    ],
)
def test_runtime_adapter_cannot_pull_create_copy_push_delete(method: str, path: str) -> None:
    provider = OllamaProvider()
    with pytest.raises(ProviderError) as exc_info:
        provider._request(method, path)
    assert exc_info.value.code == ErrorCode.DISALLOWED_ENDPOINT


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost:11434",
        "http://192.168.1.50:11434",
        "https://ollama.example.com",
        "http://0.0.0.0:11434",
    ],
)
def test_non_loopback_endpoint_refused_by_default(endpoint: str) -> None:
    with pytest.raises(ProviderError) as exc_info:
        validate_provider_endpoint(endpoint)
    assert exc_info.value.code == ErrorCode.ENDPOINT_REFUSED


def test_non_loopback_endpoint_allowed_when_explicitly_enabled() -> None:
    normalized = validate_provider_endpoint(
        "http://192.168.1.50:11434/",
        allow_non_loopback=True,
    )
    assert normalized == "http://192.168.1.50:11434"


@pytest.mark.parametrize(
    "endpoint",
    [
        "ftp://127.0.0.1:11434",
        "http://user:pass@127.0.0.1:11434",
        "",
    ],
)
def test_invalid_scheme_or_credentials_refused(endpoint: str) -> None:
    with pytest.raises(ProviderError) as exc_info:
        validate_provider_endpoint(endpoint)
    assert exc_info.value.code == ErrorCode.ENDPOINT_REFUSED
