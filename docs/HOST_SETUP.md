# Host Setup: Antigravity and Codex (MCP STDIO)

LocalAgentBridge (LAB) exposes its canonical 9-tool surface (`ADR-002`) over **STDIO** (`lab mcp-serve`).

> **Note:** Configuration examples below reflect the implemented `lab mcp-serve` STDIO contract. Live compatibility with a specific installed version of Google Antigravity or OpenAI Codex must be verified manually against that host version (`docs/ROADMAP.md` Sprint 3).

## 1. Prerequisites

1. Install LocalAgentBridge into a Python 3.12 environment:
   ```powershell
   python -m pip install -e .
   lab doctor
   ```
2. Register at least one workspace or Obsidian vault explicitly via CLI:
   ```powershell
   lab workspace register myproj C:\path\to\project
   lab vault register mynotes C:\path\to\obsidian-vault
   ```
   By default, workspaces are read-only and host egress is `metadata` (`ADR-005`).

## 2. Google Antigravity (`mcp_config.json`)

Add an entry pointing to the `lab.exe` inside your virtual environment:

```json
{
  "mcpServers": {
    "localagentbridge": {
      "command": "C:\\path\\to\\LocalAgentBridge\\.venv\\Scripts\\lab.exe",
      "args": ["mcp-serve"]
    }
  }
}
```

## 3. OpenAI Codex (`config.toml`)

```toml
[mcp_servers.localagentbridge]
command = "C:\\path\\to\\LocalAgentBridge\\.venv\\Scripts\\lab.exe"
args = ["mcp-serve"]
```

## 4. Security Reminders

- Never expose `approve`, `reject`, `apply`, shell, or model `pull`/`delete` over MCP.
- `stdout` of `lab mcp-serve` is reserved strictly for JSON-RPC 2.0 messages.
