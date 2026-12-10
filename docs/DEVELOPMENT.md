# Development Guide

## Supported baseline

- Python 3.12 x64
- Windows 10/11 x64 is the primary development and release target
- The package skeleton has no runtime dependencies

## Environment

Use a project-local virtual environment. The documented baseline uses Python's `venv` and `pip` so no extra package manager is mandatory. `uv` may be evaluated later, but must remain optional unless an ADR approves changing the baseline.

Install development dependencies with `python -m pip install -e ".[dev]"`.

## Dependency policy

- Add runtime dependencies only when a sprint requires them.
- Check Windows compatibility, maintenance activity, license, and transitive dependencies before adoption.
- Pin compatible ranges in `pyproject.toml`; CI validates the supported Python version.
- Do not commit model weights, local databases, secrets, or machine-specific configuration.
- No lock file is included in Sprint 0 because the project uses pip/setuptools and the runtime package currently has no dependencies. Revisit reproducible dependency locking when runtime dependencies are introduced.

## License status

The repository's own license is intentionally undecided. Third-party component licenses must be inventoried before redistribution or packaging. A license field placeholder in package metadata is informational, not a grant of rights.

## Change process

One coding agent writes on a branch/worktree at a time. The second agent reviews the diff and reruns relevant checks. Never overwrite user changes or commit to the default branch without explicit permission. Every handoff records changed files, commands, test results, assumptions, limitations, and the next action.
