"""Application service for read-only Obsidian Vaults (ADR-011 & ADR-005)."""

from __future__ import annotations

from localagentbridge.application.egress_service import EgressEnvelope, EgressService
from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode, FileRiskClass
from localagentbridge.domain.errors import LABError
from localagentbridge.domain.obsidian import VaultInventory, VaultNoteMetadata
from localagentbridge.ports.vault import ObsidianVaultPort


class VaultService:
    """Coordinates CLI-registered Obsidian vaults with ADR-005 egress filtering."""

    def __init__(
        self,
        reader: ObsidianVaultPort,
        egress_service: EgressService | None = None,
    ) -> None:
        self._reader = reader
        self._egress = egress_service or EgressService()
        self._vaults: dict[str, WorkspaceRecord] = {}

    def register_vault(
        self,
        vault_id: str,
        root_path: str,
        *,
        egress_mode: str = "metadata",
        allow_hardlinks: bool = False,
    ) -> WorkspaceRecord:
        record = WorkspaceRecord(
            workspace_id=vault_id,
            root_path=root_path,
            read_only=True,
            egress_mode=egress_mode,
            allow_hardlinks=allow_hardlinks,
        )
        self._vaults[vault_id] = record
        return record

    def get_vault(self, vault_id: str) -> WorkspaceRecord:
        record = self._vaults.get(vault_id)
        if record is None:
            raise LABError(ErrorCode.NOT_FOUND, f"Vault {vault_id!r} is not registered.")
        return record

    def inspect_vault(self, vault_id: str, *, max_notes: int = 500) -> VaultInventory:
        vault = self.get_vault(vault_id)
        notes = self._reader.list_notes(vault, max_notes=max_notes)
        all_tags = tuple(sorted({tag for n in notes for tag in n.tags}))
        return VaultInventory(
            vault_id=vault_id,
            note_count=len(notes),
            unique_tags=all_tags,
            notes=tuple(notes),
        )

    def inspect_vault_for_host(self, vault_id: str, *, max_notes: int = 500) -> EgressEnvelope:
        """Return metadata-only vault summary for host agents (ADR-005)."""
        inv = self.inspect_vault(vault_id, max_notes=max_notes)
        return self._egress.filter_metadata(
            {
                "vault_id": inv.vault_id,
                "note_count": inv.note_count,
                "unique_tags": list(inv.unique_tags),
                "notes": [
                    {
                        "relative_path": n.relative_path,
                        "title": n.title,
                        "tags": list(n.tags),
                        "wikilinks": list(n.wikilinks),
                        "size_bytes": n.size_bytes,
                    }
                    for n in inv.notes
                ],
            },
            provenance="lab.obsidian.metadata",
        )

    def search_vault(
        self, vault_id: str, query: str, *, max_results: int = 20
    ) -> list[VaultNoteMetadata]:
        vault = self.get_vault(vault_id)
        return self._reader.search_notes(vault, query, max_results=max_results)

    def read_note_text_bounded(
        self,
        vault_id: str,
        relative_path: str,
        *,
        max_bytes: int = 65536,
    ) -> str:
        """Read bounded note text inside a registered vault (for internal analysis only)."""
        vault = self.get_vault(vault_id)
        return self._reader.read_note_bounded(vault, relative_path, max_bytes=max_bytes)

    def read_note_excerpt_for_host(
        self,
        vault_id: str,
        relative_path: str,
    ) -> EgressEnvelope:
        """Return bounded, redacted note excerpt only if vault opted into 'excerpts'."""
        vault = self.get_vault(vault_id)
        text = self._reader.read_note_bounded(vault, relative_path)
        return self._egress.filter_excerpt(
            vault,
            text,
            risk_class=FileRiskClass.R0,
            metadata={"vault_id": vault_id, "relative_path": relative_path},
        )
