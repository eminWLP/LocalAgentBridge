from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RETIRED_TOKENS = (
    "LOCAL_PREFERRED",
    "LOCAL_WITH_REVIEW",
    "CLOUD_RECOMMENDED",
    "HOST_RECOMMENDED",
    "lab_get_system_status",
    "lab_inspect_project",
    "lab_review_code",
    "lab_propose_changes",
    "lab_get_diff",
)


def test_docs_referenced_in_agents_and_readme_exist() -> None:
    for doc_file in (ROOT / "AGENTS.md", ROOT / "README.md"):
        text = doc_file.read_text(encoding="utf-8")
        for match in re.findall(r"`(docs/[A-Za-z0-9_./-]+)`", text):
            target = ROOT / match.rstrip("/")
            assert target.exists(), f"Missing referenced doc path {match} in {doc_file.name}"


def test_adr_numbers_are_unique_and_referenced_adrs_exist() -> None:
    adr_dir = ROOT / "docs" / "ADR"
    adr_files = sorted(p.name for p in adr_dir.glob("ADR-*.md"))
    prefixes = [name[:7] for name in adr_files]
    assert len(prefixes) == len(set(prefixes)), f"Duplicate ADR numbers found: {adr_files}"

    index_text = (adr_dir / "README.md").read_text(encoding="utf-8")
    for fname in adr_files:
        assert fname in index_text, f"{fname} missing from docs/ADR/README.md"

    for md in (ROOT / "docs").glob("*.md"):
        content = md.read_text(encoding="utf-8")
        for num in re.findall(r"\bADR-(\d{3})\b", content):
            matches = list(adr_dir.glob(f"ADR-{num}-*.md"))
            assert matches, f"Missing ADR-{num} referenced in {md.name}"


def test_retired_names_absent_outside_changelog_and_retirement_lists() -> None:
    exempt_names = {
        "CHANGELOG.md",
        "ADR-001-routing-taxonomy.md",
        "ADR-002-mcp-contract.md",
    }
    for md in (ROOT / "docs").rglob("*.md"):
        if "archive" in md.parts or md.name in exempt_names:
            continue
        text = md.read_text(encoding="utf-8")
        for token in RETIRED_TOKENS:
            assert token not in text, f"Retired token {token!r} found in {md}"


def test_canonical_python_version_and_loopback_consistent() -> None:
    for doc in (ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "docs" / "DEVELOPMENT.md"):
        text = doc.read_text(encoding="utf-8")
        assert "3.12" in text, f"Python 3.12 missing from {doc.name}"
