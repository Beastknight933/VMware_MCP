# Universal VMware Workstation MCP: Client Configuration Guide

This document provides verified configuration files and connection instructions for integrating the Universal VMware Workstation MCP Server with modern AI agent clients:

1. **Google Antigravity**
2. **OpenAI Codex**
3. **Claude Code / Claude Desktop**
4. **Generic MCP Clients (stdio & Streamable HTTP / SSE)**

The server adheres strictly to the official Model Context Protocol (MCP) standard without proprietary or agent-specific vendor locks.

---

## 1. Google Antigravity

Google Antigravity supports both Native Windows execution (stdio) and Docker containerized execution (Streamable HTTP).

### Mode A: Native Windows Deployment (Recommended for Local Machine)
Place the following in your Antigravity workspace or global configuration (`~/.antigravity/mcp_config.json`):

```json
{
  "mcpServers": {
    "vmware": {
      "command": "python",
      "args": ["-m", "vmware_mcp", "--transport", "stdio"],
      "env": {
        "VMWARE_MCP_DEPLOYMENT_MODE": "native_windows",
        "VMWARE_MCP_LOG_LEVEL": "INFO",
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
```

### Mode B: Docker Container Deployment
When running the MCP server inside Docker (`docker compose up -d`):

```json
{
  "mcpServers": {
    "vmware": {
      "url": "http://127.0.0.1:8000/mcp",
      "description": "Universal VMware Workstation Pro MCP Server"
    }
  }
}
```

---

## 2. OpenAI Codex

OpenAI Codex interfaces with Model Context Protocol servers through its configuration file (`~/.codex/config.json`).

### Mode A: Native Windows (stdio)
```json
{
  "mcpServers": {
    "vmware-workstation": {
      "command": "python",
      "args": ["-m", "vmware_mcp", "--transport", "stdio"],
      "env": {
        "VMWARE_MCP_DEPLOYMENT_MODE": "native_windows",
        "VMWARE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

### Mode B: Docker Container (Streamable HTTP)
```json
{
  "mcpServers": {
    "vmware-workstation": {
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

---

## 3. Claude Code & Claude Desktop

### Claude Desktop Configuration
File location on Windows: `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "vmware-workstation": {
      "command": "python",
      "args": ["-m", "vmware_mcp", "--transport", "stdio"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "VMWARE_MCP_DEPLOYMENT_MODE": "native_windows",
        "VMWARE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

### Claude Code CLI Command
To add the server dynamically to Claude Code:

**Native Windows**:
```bash
claude mcp add vmware -- python -m vmware_mcp --transport stdio
```

**Docker Container**:
```bash
claude mcp add vmware --transport sse http://127.0.0.1:8000/mcp
```

---

## 4. Generic MCP Clients

Any client supporting JSON-RPC 2.0 over standard I/O (stdio) or Streamable HTTP / Server-Sent Events (SSE) can connect to the server.

### Stdio JSON-RPC Configuration
```json
{
  "command": "python",
  "args": ["-m", "vmware_mcp", "--transport", "stdio"],
  "env": {
    "PYTHONUNBUFFERED": "1"
  }
}
```

### Streamable HTTP / SSE Endpoint
```
http://127.0.0.1:8000/mcp
```

### Health Check & Liveness Probe
```
GET http://127.0.0.1:8000/health
GET http://127.0.0.1:8000/ping
```

---

## 5. Verification & Client Lifecycle Testing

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
            result = await session.call_tool("vmware_hypervisor_diagnostics", {})
            print("Diagnostics Output:", result.content[0].text[:200])

asyncio.run(test_mcp_client())
```

---

## 6. Structured Error Handling

All tools return structured MCP errors conforming to the domain error taxonomy:
- `ERR_NOT_FOUND`: VM or file does not exist.
- `ERR_INVALID_STATE`: VM is already running or powered off.
- `ERR_AUTHENTICATION`: In-guest credentials invalid.
- `ERR_UNSUPPORTED_CAPABILITY`: Requested feature requires the Windows Host Bridge.
- `ERR_PATH_TRAVERSAL`: VMX path violates allowed root containment boundaries.

Clients receive structured error metadata in `CallToolResult(isError=True)` containing the machine-readable error code, human-readable message, and actionable remediation steps.
