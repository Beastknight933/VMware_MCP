# Docker Deployment and Windows Host Bridge Integration Guide

This guide details the containerized deployment mode of the **Universal VMware Workstation Model Context Protocol (MCP) Server**, interfacing with the **Windows Host Bridge** daemon running on the host machine.

---

## Architecture Overview

The Universal VMware Workstation MCP platform is architected around two synergistic runtimes:

```
┌────────────────────────────────────────────────────────┐
│                   MCP Client Application               │
│      (Google Antigravity, Claude Code, Codex, etc.)    │
└───────────────────────────┬────────────────────────────┘
                            │  Streamable HTTP / SSE (Port 8000)
                            ▼
┌────────────────────────────────────────────────────────┐
│          Docker Container Runtime (Linux/Alpine)       │
│                                                        │
│  - universal-vmware-mcp (Python 3.12, UID 10001)       │
│  - Exposes 131 Universal MCP Tools                     │
│  - Manages Virtual Disk / VMX parsing / Diagnostics    │
│  - Health Check Endpoint (/health, /ping)              │
│  - Dynamic Tool Registry & Security Sandbox            │
│  - Configurable Host Gateway Discovery                 │
└───────────────────────────┬────────────────────────────┘
                            │  Authenticated HTTP + HMAC-SHA256
                            │  Target: http://host.docker.internal:8698
                            ▼
┌────────────────────────────────────────────────────────┐
│            Windows Host Bridge (Session 1+)            │
│            vmware-host-bridge.exe / python             │
│                                                        │
│  - Runs inside logged-in interactive Windows desktop   │
│  - Native Win32 Viewport Surface & Framebuffer Grab    │
│  - SendInput Hardware Scancode Injection               │
│  - AttachThreadInput Foolproof Window Focus            │
│  - Win32 Clipboard Sync & Process Mapping              │
│  - Host VMware Services & VMnet Adapter Discovery      │
└────────────────────────────────────────────────────────┘
```

---

## Network Requirements

| Endpoint | Protocol | Port | Direction | Source | Destination | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **MCP Server** | HTTP / SSE | `8000` | Inbound | MCP Client | Docker Container | MCP JSON-RPC protocol transport (`/mcp`), health monitoring (`/health`) |
| **Host Bridge** | HTTP (HMAC) | `8698` | Inbound | Docker Container | Windows Host | Host Bridge RPC for GUI, screenshots, Win32 processes, services |
| **Host Named Pipe**| Win32 IPC | `\\.\pipe\vmware_mcp_bridge` | Local | Host Process | Host Process | Low-latency local IPC (Native Windows mode only) |

### Host Resolution inside Docker
Docker Desktop on Windows automatically defines `host.docker.internal` pointing to the host's internal gateway IP.
In `docker-compose.yml`, this is guaranteed across all container engines via:
```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

If running Docker under custom Linux or WSL2 setups, the MCP server automatically probes `/proc/net/route` to discover the default network gateway IP (e.g. `172.17.0.1`).

---

## Windows Defender Firewall Configuration

Because Docker containers reside in a bridged subnet (typically `172.16.0.0/12` or `192.168.65.0/24`), Windows Defender Firewall may block inbound traffic to port `8698` by default.

### Automated Firewall Setup (PowerShell as Administrator)

Open PowerShell as Administrator on the Windows host and execute:

```powershell
# Create an inbound firewall rule allowing Docker subnets to access Host Bridge port 8698
New-NetFirewallRule -DisplayName "Universal VMware MCP Host Bridge (Docker)" `
    -Direction Inbound `
    -LocalPort 8698 `
    -Protocol TCP `
    -Action Allow `
    -RemoteAddress 172.16.0.0/12,192.168.65.0/24,10.0.0.0/8,127.0.0.1 `
    -Profile Any `
    -Description "Allows containerized VMware MCP server to communicate with the Windows Host Bridge"
```

To verify the rule is active:
```powershell
Get-NetFirewallRule -DisplayName "Universal VMware MCP Host Bridge (Docker)" | Format-Table Name, DisplayName, Enabled, Direction, Action
```

---

## Secure Secret & Token Pairing

To guarantee that only authorized containers can execute operations on the Windows desktop, all requests between the container and the Host Bridge are authenticated via a 256-bit cryptographic pairing token using HMAC-SHA256 and anti-replay timestamp verification (60-second window).

### 1. Generating a Token on the Windows Host
Run the following command on the host:
```bash
python -m vmware_mcp.bridge --generate-token
```
Or with the compiled standalone executable:
```bash
.\dist\vmware-host-bridge.exe --generate-token
```
This generates and saves the token to `%LOCALAPPDATA%\.vmware_mcp\bridge_token.json`.

### 2. Injecting the Secret into Docker

#### Option A: Via Environment Variable (`.env`)
Create a `.env` file from the provided `.env.example`:
```bash
cp .env.example .env
```
Edit `.env`:
```ini
VMWARE_MCP_PORT=8000
VMWARE_MCP_BRIDGE_URL=http://host.docker.internal:8698
VMWARE_MCP_BRIDGE_TOKEN=your_64_character_hex_token_here
```

#### Option B: Via Docker Secrets Mount
Place the plain text token in a secret file:
```bash
echo "your_64_character_hex_token_here" > ./secrets/bridge_token.txt
```
Mount `/run/secrets/bridge_token` into the container. The MCP server automatically checks `/run/secrets/bridge_token` during startup.

---

## Deployment with Docker Compose

### Starting the Services

1. **Start the Windows Host Bridge** on the Windows desktop (Session 1+):
   ```powershell
   .\dist\vmware-host-bridge.exe
   ```
2. **Launch the Docker Container**:
   ```bash
   docker compose up -d
   ```

### Inspecting Container Health & Logs
Check container health status:
```bash
docker compose ps
```
Output:
```
NAME                    IMAGE                         STATUS                    PORTS
universal-vmware-mcp    universal-vmware-mcp:latest   Up 2 minutes (healthy)    0.0.0.0:8000->8000/tcp
```

View real-time structured logs:
```bash
docker compose logs -f vmware-mcp
```

Query the structured `/health` endpoint directly:
```bash
curl http://127.0.0.1:8000/health
```
Response:
```json
{
  "status": "healthy",
  "server": "universal-vmware-mcp",
  "version": "0.1.0",
  "deployment_mode": "docker",
  "uptime_seconds": 125.4,
  "bridge": {
    "deployment_mode": "docker",
    "configured_url": "http://host.docker.internal:8698",
    "reachable": true,
    "latency_ms": 1.84,
    "status": "healthy"
  },
  "hypervisor": {
    "installed": true,
    "version": "25.0.1",
    "build_number": "25219725",
    "release_series": "25H2"
  }
}
```

---

## Container Restart & Resilience Policies

The production `docker-compose.yml` configures:
- `restart: unless-stopped`: Ensures the MCP server automatically restarts if the Docker daemon or machine reboots.
- `healthcheck`: Probes `python -m vmware_mcp.health` every 20 seconds.
- `stop_signal: SIGTERM` & `stop_grace_period: 15s`: Ensures in-flight operations and logs are flushed cleanly before process exit.
- Automatic Bridge Reconnect: If the Windows Host Bridge restarts, the container automatically retries and re-authenticates on the next request without dropping container state.

---

## Troubleshooting Connectivity

### 1. `ERR_UNSUPPORTED_CAPABILITY: windows_host_bridge`
- **Cause**: The container cannot reach `http://host.docker.internal:8698`.
- **Remediation**:
  1. Verify the bridge is running on the host (`Test-NetConnection -Port 8698 127.0.0.1`).
  2. Verify the Windows Firewall rule is active.
  3. Inside the container, run: `docker exec -it universal-vmware-mcp python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:8698/health').read())"`.

### 2. `ERR_UNAUTHORIZED: Invalid pairing token`
- **Cause**: Token mismatch or clock drift > 60 seconds between container and host.
- **Remediation**:
  1. Synchronize host and container system clocks.
  2. Ensure `VMWARE_MCP_BRIDGE_TOKEN` matches `%LOCALAPPDATA%\.vmware_mcp\bridge_token.json`.

### 3. `ERR_SESSION_ZERO_ISOLATION`
- **Cause**: The Windows Host Bridge was launched as a Windows Service or non-interactive task in Session 0.
- **Remediation**: Launch the bridge inside the interactive user desktop (Session 1+) via Startup folder or Task Scheduler with "Run only when user is logged on".
