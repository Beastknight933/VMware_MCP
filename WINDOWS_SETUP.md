# WINDOWS INSTALLATION & CONFIGURATION GUIDE: UNIVERSAL VMWARE WORKSTATION MCP

This guide explains how to install, configure, verify, and connect the **Universal VMware Workstation MCP Server** on a Windows host machine.

---

## 1. System Prerequisites

1. **Host Operating System**: Windows 10 64-bit or Windows 11 64-bit (Tested on Windows 11 Pro Build 26200).
2. **Hypervisor**: VMware Workstation Pro 25H2 (Build `25.0.1.25219725`) or 26H1.
3. **Python Runtime**: Python 3.10, 3.11, or 3.12 (Tested on Python 3.12.10).
4. **Privileges**: Standard User account (Elevated UAC is only required for host virtual network interface bridging).

---

## 2. Installation Steps

### 2.1 Clone or Download Repository
Ensure the project is placed in your desired workspace:
```powershell
cd C:\Users\<Username>\Documents\GitHub\VMware_MCP
```

### 2.2 Install Dependencies
Install the required packages using pip:
```powershell
python -m pip install --upgrade pip
python -m pip install mcp pydantic pydantic-settings pytest pytest-asyncio
```

---

## 3. Configuration & Environment Variables

All settings are centrally managed via `vmware_mcp/config.py` and can be overridden using environment variables prefixed with `VMWARE_MCP_`:

| Environment Variable | Default Value | Description |
| :--- | :--- | :--- |
| `VMWARE_MCP_INSTALL_PATH` | *Auto-detected from Windows Registry* | Explicit override path to VMware Workstation installation directory. |
| `VMWARE_MCP_LOG_LEVEL` | `INFO` | Logging verbosity: `DEBUG`, `INFO`, `WARNING`, `ERROR`. |
| `VMWARE_MCP_DEFAULT_TIMEOUT_SEC`| `30.0` | Subprocess timeout for fast CLI queries (seconds). |
| `VMWARE_MCP_EXTENDED_TIMEOUT_SEC`| `120.0` | Subprocess timeout for heavy operations like VM boot (seconds). |
| `VMWARE_MCP_AUDIT_LOG_ENABLED` | `true` | Enables append-only JSONL recording of all operations. |
| `VMWARE_MCP_AUDIT_LOG_PATH` | `%USERPROFILE%\.vmware_mcp\logs\audit.jsonl` | File location for the structured audit trail. |
| `VMWARE_MCP_TRANSPORT` | `stdio` | Transport mode: `stdio` or `http`. |
| `VMWARE_MCP_HTTP_PORT` | `8000` | Local port when running under Streamable HTTP. |
| `VMWARE_MCP_HTTP_HOST` | `127.0.0.1` | Local bind address for HTTP. |

---

## 4. Running the Server

### 4.1 Running via Standard I/O (`stdio`)
This is the default mode used by MCP clients (Claude Desktop, Claude Code, Antigravity, Codex):
```powershell
python -m vmware_mcp
```

### 4.2 Running via Streamable HTTP (Daemon Mode)
If you wish to expose the MCP server as a local HTTP service:
```powershell
python -m vmware_mcp --transport http --host 127.0.0.1 --port 8000
```
The server will listen at `http://127.0.0.1:8000/mcp`.

---

## 5. Client Integration Configurations

### 5.1 Google Antigravity / Gemini CLI
Add the server to your `settings.json` or MCP configuration file:
```json
{
  "mcpServers": {
    "vmware-workstation": {
      "command": "python",
      "args": ["-m", "vmware_mcp"],
      "cwd": "C:\\Users\\gaumi\\Documents\\GitHub\\VMware_MCP",
      "env": {
        "VMWARE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

### 5.2 Claude Desktop (`claude_desktop_config.json`)
Open `%APPDATA%\Claude\claude_desktop_config.json` and configure:
```json
{
  "mcpServers": {
    "vmware": {
      "command": "python",
      "args": [
        "-m",
        "vmware_mcp"
      ],
      "cwd": "C:\\Users\\gaumi\\Documents\\GitHub\\VMware_MCP"
    }
  }
}
```

### 5.3 Claude Code
Add the server dynamically using the Claude Code CLI:
```powershell
claude mcp add vmware -- python -m vmware_mcp
```

---

## 6. Verification & Quality Assurance

Run the comprehensive automated test suite to verify all foundational components on your host:
```powershell
python -m pytest -v
```

All 34 unit tests should pass with zero failures:
```
tests/test_audit.py PASSED
tests/test_config.py PASSED
tests/test_discovery.py PASSED
tests/test_exceptions.py PASSED
tests/test_logging.py PASSED
tests/test_process.py PASSED
tests/test_server.py PASSED
tests/test_services.py PASSED
tests/test_tools.py PASSED
============================= 34 passed in 2.18s ==============================
```

---

## 7. Audit Trail Inspection

Review live operation events, execution latencies, and sanitized parameters:
```powershell
Get-Content "$env:USERPROFILE\.vmware_mcp\logs\audit.jsonl" | Select-Object -Last 10
```
