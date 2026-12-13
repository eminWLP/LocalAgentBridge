"""Workspace & Obsidian Vault inspection tool handler (Category: workspace)."""

from __future__ import annotations

from collections import Counter
from pathlib import PurePosixPath
from typing import Any

from localagentbridge.tools.categories import ToolContext


def handle_inspect_workspace(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Return bounded file/note inventory with extension breakdown and total bytes."""
    target_id = str(args["workspace_id"])
    max_files = int(args.get("max_files", 200))
    _, is_vault = ctx.resolve_workspace_or_vault(target_id)
    if is_vault and ctx.vault_service is not None:
        return ctx.vault_service.inspect_vault_for_host(target_id, max_notes=max_files).to_dict()

    files = ctx.workspace_service.inspect_files(target_id, max_files=max_files)
    ext_counts: Counter[str] = Counter()
    total_bytes = 0
    for f in files:
        total_bytes += f.size_bytes
        suffix = PurePosixPath(f.relative_path.replace("\\", "/")).suffix.lower() or "(no_ext)"
        ext_counts[suffix] += 1

    return ctx.egress_service.filter_metadata(
        {
            "workspace_id": target_id,
            "file_count": len(files),
            "total_bytes": total_bytes,
            "extension_breakdown": dict(ext_counts.most_common(12)),
            "files": [
                {"relative_path": f.relative_path, "size_bytes": f.size_bytes} for f in files
            ],
        },
        provenance="lab.inspect_workspace",
    ).to_dict()
