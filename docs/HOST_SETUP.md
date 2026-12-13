# Host Setup: Antigravity and Codex (MCP STDIO)

LocalAgentBridge (LAB) exposes its canonical 9-tool surface (`ADR-002`) over **STDIO** (`lab mcp-serve`), including MCP `initialize.instructions`, `ping`, and UTF-8 responses.

## 1. Automatic One-Command Setup (Recommended)

1. Register at least one workspace or Obsidian vault explicitly via CLI:
   ```powershell
   .venv\Scripts\lab.exe workspace register myproj C:\path\to\project
   .venv\Scripts\lab.exe vault register mynotes C:\path\to\obsidian-vault
   ```
   By default, workspaces are read-only and host egress is `metadata` (`ADR-005`).

2. Register LocalAgentBridge automatically in **Google Antigravity** (`~/.gemini/antigravity/mcp_config.json`), **OpenAI Codex** (`~/.codex/config.toml`), and install the Antigravity efficiency skill (`~/.gemini/config/skills/localagentbridge/SKILL.md`):
   ```powershell
   .venv\Scripts\lab.exe host install --target all
   .venv\Scripts\lab.exe host status
   ```
   `lab host install` creates `.bak` backups of existing config files and preserves all existing MCP servers and settings.

## 2. Manual Configuration Snippets

### Google Antigravity (`~/.gemini/antigravity/mcp_config.json`)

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

### OpenAI Codex (`~/.codex/config.toml`)

```toml
[mcp_servers.localagentbridge]
command = "C:\\path\\to\\LocalAgentBridge\\.venv\\Scripts\\lab.exe"
args = ["mcp-serve"]
```

## 3. Security Reminders

- Never expose `approve`, `reject`, `apply`, shell, or model `pull`/`delete` over MCP.
- `stdout` of `lab mcp-serve` is reserved strictly for JSON-RPC 2.0 messages.
