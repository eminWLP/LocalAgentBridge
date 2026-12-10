from localagentbridge.cli import build_parser


def test_cli_help_is_available(capsys) -> None:  # type: ignore[no-untyped-def]
    try:
        build_parser().parse_args(["--help"])
    except SystemExit as error:
        assert error.code == 0
    assert "Local-first bridge" in capsys.readouterr().out


def test_cli_version_is_available(capsys) -> None:  # type: ignore[no-untyped-def]
    try:
        build_parser().parse_args(["--version"])
    except SystemExit as error:
        assert error.code == 0
    assert "lab 0.1.0" in capsys.readouterr().out
