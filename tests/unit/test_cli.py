import pytest

from localagentbridge.cli.app import build_parser, main


def test_cli_help_is_available(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        build_parser().parse_args(["--help"])
    assert error.value.code == 0
    assert "Local-first bridge" in capsys.readouterr().out


def test_cli_version_is_available(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        build_parser().parse_args(["--version"])
    assert error.value.code == 0
    assert "lab 0.1.0" in capsys.readouterr().out


def test_cli_main_returns_zero_on_empty_args() -> None:
    assert main([]) == 0
