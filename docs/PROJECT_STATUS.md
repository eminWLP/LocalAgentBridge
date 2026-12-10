# Project Status

- Product: LocalAgentBridge
- Product version: 0.1.0
- Current phase: Sprint 0 — repository foundation
- Implementation status: package skeleton created; no provider/MCP/product features implemented
- Target: Windows 10/11 x64, Python 3.12
- Integration direction: future companion subsystem for EminBrain; not yet implemented

## Sprint 0 verification

Run on a clean Windows Python 3.12 environment:

```powershell
python -m pip install -e ".[dev]"
lab --help
lab --version
ruff check .
ruff format --check .
mypy src
pytest --cov=localagentbridge --cov-report=term-missing
```

Do not mark Sprint 0 complete until these checks pass on the target environment and CI is green.
