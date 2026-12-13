# Project Status

- Product: LocalAgentBridge
- Product version: 0.1.0
- Current phase: Sprint 0–8 core + Obsidian Vault (`ADR-011`) implemented & tested
- Implementation status: modular monolith implemented across `domain`, `ports`, `application`, `infrastructure`, `mcp`, `tools`, `skills`, `cli`, `desktop`
- Target: Windows 10/11 x64, Python 3.12
- Integration direction: future companion subsystem for EminBrain (`ADR-009`); not yet implemented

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
