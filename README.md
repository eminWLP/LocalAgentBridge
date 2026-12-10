# LocalAgentBridge

LocalAgentBridge (LAB) is a Windows-first, local-first task and tool bridge. It is designed to connect coding agents such as Antigravity and Codex to local models and a small, permissioned set of tools.

**Current status: Sprint 0 — repository foundation.** No model provider, MCP server, web search, workspace reader, patch writer, plugin runner, or desktop UI is implemented yet.

## Principles

- No paid LLM API is required by the product design.
- Ollama is the planned default local provider; llama.cpp server is optional.
- Workspace access starts read-only.
- File changes require explicit approval inside LAB.
- No generic shell access, automatic model downloads, telemetry, or third-party plugin execution by default.
- Security decisions are enforced by application code, never by model output.

## Requirements

- Windows 10/11 x64
- Python 3.12 x64

## Development setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Initial checks

```powershell
lab --help
lab --version
ruff check .
ruff format --check .
mypy src
pytest --cov=localagentbridge --cov-report=term-missing
```

The initial CLI intentionally has only help and version. Sprint 0 must not download models or require Ollama.

## Documentation

Start with `AGENTS.md`, then read only the documents relevant to your task:

- `docs/PRD.md` — product scope and acceptance
- `docs/ARCHITECTURE.md` — component boundaries
- `docs/SECURITY.md` — mandatory security model
- `docs/ROADMAP.md` — sprint boundaries and exit criteria
- `docs/AI_WORKFLOW.md` — free-plan AI development workflow
- `docs/DEVELOPMENT.md` and `docs/TESTING.md` — contributor practices
- `docs/ADR/` — accepted architectural decisions

## Relationship to EminBrain

LocalAgentBridge is intended to become the local execution and agent-interop subsystem used by the broader EminBrain second-brain product. It remains a separately testable package and process. EminBrain should integrate through documented local interfaces (initially MCP STDIO and, where justified later, a narrow local API); it must not bypass LAB's permission policy or write-approval boundary. This integration is a future product integration, not implemented in Sprint 0.

## License

A project license has deliberately not been selected yet. Do not redistribute this repository as an open-source-licensed project until the owner chooses a license and third-party notices are reviewed.
