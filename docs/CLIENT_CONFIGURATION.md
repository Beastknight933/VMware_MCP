# Universal VMware Desktop Hypervisor MCP: Client Configuration Guide
## Multi-Client & Cross-Platform Connection Guide (Windows, Linux, macOS & Docker)

This document provides verified configuration files and automated setup instructions for integrating the **Universal VMware Desktop Hypervisor MCP Server** with modern AI agent clients:

1. **Google Antigravity**
2. **OpenAI Codex**
3. **Claude Code & Claude Desktop**
4. **Generic MCP Clients (stdio & Streamable HTTP / SSE)**

> [!TIP]
> **Unified Agent Contract**: The same MCP server and tool interface (131 registered tools) are shared across Windows, Linux, macOS, and Docker. Your AI agent does not need different implementations or tool definitions when migrating between operating systems.

---

## 1. Automated Configuration Generator (`config-client`)

The server includes an automated configuration generator that can preview or directly install client configurations into their standard locations across Windows, Linux, and macOS:

```bash
# Automatically write configuration for Google Antigravity (stdio):
vmware-mcp config-client --client antigravity --transport stdio --write

# Automatically write configuration for Claude Desktop (stdio):
vmware-mcp config-client --client claude --transport stdio --write

# Automatically write configuration for OpenAI Codex (stdio):
vmware-mcp config-client --client codex --transport stdio --write

# Generate Streamable HTTP / SSE configuration on custom port:
vmware-mcp config-client --client antigravity --transport http --port 8000
```

When using `--write`, the generator safely merges the `vmware` entry into your existing configuration without deleting or overwriting other configured MCP servers.

---

## 2. Google Antigravity

Google Antigravity supports both local execution (stdio) and continuous HTTP / SSE daemon execution.

### Standard Configuration File Locations:
- **Windows**: `%USERPROFILE%\.antigravity\mcp_config.json`
- **Linux**: `~/.antigravity/mcp_config.json`
- **macOS**: `~/.antigravity/mcp_config.json`

### Mode A: Native Stdio (Recommended for Local Machine)
```json
{
  "mcpServers": {
    "vmware": {
      "command": "python",
      "args": ["-m", "vmware_mcp", "--transport", "stdio"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "VMWARE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```
*(Tip: Replace `"python"` with the absolute path to your virtual environment interpreter if not globally activated, e.g. `/home/user/VMware_MCP/.venv/bin/python` or `C:\\Users\\user\\VMware_MCP\\.venv\\Scripts\\python.exe`).*

### Mode B: Streamable HTTP / SSE (Local Daemon or Docker Container)
When running as a background service (`vmware-mcp install-service`) or in Docker (`docker compose up -d`):

```json
{
  "mcpServers": {
    "vmware": {
      "url": "http://127.0.0.1:8000/mcp",
      "transport": "sse",
      "description": "Universal VMware Desktop Hypervisor MCP Server"
    }
  }
}
```

---

## 3. OpenAI Codex

OpenAI Codex interfaces with Model Context Protocol servers through its configuration file.

### Standard Configuration File Locations:
- **Windows**: `%USERPROFILE%\.codex\config.json`
- **Linux**: `~/.codex/config.json`
- **macOS**: `~/.codex/config.json`

### Mode A: Native Stdio
```json
{
  "mcpServers": {
    "vmware": {
      "command": "python",
      "args": ["-m", "vmware_mcp", "--transport", "stdio"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "VMWARE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

### Mode B: Streamable HTTP / SSE
```json
{
  "mcpServers": {
    "vmware": {
      "url": "http://127.0.0.1:8000/mcp",
      "transport": "sse"
    }
  }
}
```

---

## 4. Claude Code & Claude Desktop

### Claude Desktop Configuration File Locations:
- **Windows**: `%APPDATA%\Claude\claude_desktop_config.json`
- **Linux**: `~/.config/Claude/claude_desktop_config.json`
- **macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`

### Mode A: Stdio Configuration
```json
{
  "mcpServers": {
    "vmware": {
      "command": "python",
      "args": ["-m", "vmware_mcp", "--transport", "stdio"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "VMWARE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

### Mode B: Streamable HTTP / SSE Configuration
```json
{
  "mcpServers": {
    "vmware": {
      "url": "http://127.0.0.1:8000/mcp",
      "transport": "sse"
    }
  }
}
```

---

## 5. Generic MCP Clients

Any client conforming to the Model Context Protocol specification can interact with the server.

### Standard I/O (stdio) Command
```json
{
  "command": "python",
  "args": ["-m", "vmware_mcp", "--transport", "stdio"],
  "env": {
    "PYTHONUNBUFFERED": "1"
  }
}
```

### Streamable HTTP Endpoints
- **MCP SSE Protocol**: `http://127.0.0.1:8000/mcp`
- **Health Check**: `GET http://127.0.0.1:8000/health`
- **Liveness Ping**: `GET http://127.0.0.1:8000/ping`

---

## 6. Programmatic Verification with Official MCP Python SDK

You can verify connection and tool discovery from any Python environment using the official `mcp` client SDK:

```python
import asyncio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

async def test_mcp_client():
    server_params = StdioServerParameters(
        command="python",
        args=["-m", "vmware_mcp", "--transport", "stdio"],
    )

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            # 1. Initialize Handshake
            init_result = await session.initialize()
            print("Connected to:", init_result.serverInfo.name, init_result.serverInfo.version)

            # 2. Discover Tools
            tools = await session.list_tools()
            print(f"Discovered {len(tools.tools)} VMware tools")

            # 3. Execute Tool Call
            result = await session.call_tool("vmware_health", {})
            print("Health Output:", result.content[0].text[:200])

asyncio.run(test_mcp_client())
```

---

## 7. Structured Error Taxonomy

All tools return structured MCP errors conforming to domain taxonomy:
- `ERR_NOT_FOUND`: VM or file does not exist.
- `ERR_INVALID_STATE`: VM is already running, suspended, or powered off.
- `ERR_AUTHENTICATION`: In-guest credentials invalid.
- `ERR_ARCHITECTURE_INCOMPATIBLE`: Attempting to run x86 VM on Apple Silicon ARM64 host.
- `ERR_MACOS_PERMISSION_DENIED`: Missing macOS Accessibility or Screen Recording privacy permission.
- `ERR_DESKTOP_LOCKED`: Host desktop is locked during interactive GUI coordinate injection.
- `ERR_UNSUPPORTED_CAPABILITY`: Requested feature requires the Host Bridge or is unsupported by hypervisor.
- `ERR_PATH_TRAVERSAL`: VMX or storage path violates allowed root containment boundaries.
