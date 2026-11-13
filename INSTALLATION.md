# Universal VMware Desktop Hypervisor MCP - Installation & Deployment Guide
## Cross-Platform Distribution for Windows, Linux, macOS, and Docker

This document provides complete instructions for installing, configuring, verifying, and deploying the **Universal VMware Desktop Hypervisor Model Context Protocol (MCP) Server** across **Native Windows**, **Native Linux**, **Native macOS (VMware Fusion)**, and **Docker** container environments.

---

## 1. Security & Privilege Principles

> [!IMPORTANT]
> **Zero Silent Privilege Elevation**: Universal VMware MCP operates strictly within the non-elevated user context.
> - **No `sudo` or `runas` required**: The MCP server, virtual environments, user daemons (systemd user services, macOS LaunchAgents, Windows Startup shortcuts), and client configurations install into user space (`~/.local`, `~/Library`, `%APPDATA%`).
> - **Interactive Desktop Context**: GUI automation operations (window enumeration, screenshot capture, coordinate input injection) operate strictly in the user's interactive graphical desktop session (never in Windows Session 0 or non-interactive root environments).
> - **Controlled Execution**: Only explicitly authorized hypervisor and diagnostic binaries are executed; arbitrary host commands are strictly rejected.

---

## 2. System Requirements

### Host Operating Systems & Hypervisors

| Platform | Supported OS Releases | Hypervisor Backend | CPU Architectures |
| :--- | :--- | :--- | :--- |
| **Windows** | Windows 10 (19045+) / Windows 11 (22621+) | VMware Workstation Pro 25H2 (25.0.1+) | `x86_64` (AMD64) |
| **Linux** | Ubuntu 22.04/24.04, Debian 12, Fedora 39+, Arch, RHEL 9+ | VMware Workstation Pro 25H2 (25.0.1+) | `x86_64` (AMD64) |
| **macOS** | macOS Monterey (12+), Ventura (13+), Sonoma (14+), Sequoia (15+) | VMware Fusion 13.x / 14.x / Tech Preview | `arm64` (Apple Silicon M1-M4) & `x86_64` (Intel) |
| **Docker** | Any Docker engine with Linux container support | Routes to Host Companion Bridge | `x86_64`, `arm64` |

> [!NOTE]
> **Apple Silicon Virtualization Boundary**: Apple Silicon (`arm64`) hosts virtualize ARM64 guest operating systems natively. In accordance with Apple `Hypervisor.framework` specifications, x86/x86_64 virtual machines cannot run on Apple Silicon and are cleanly intercepted with `ERR_ARCHITECTURE_INCOMPATIBLE`.

### Runtime Prerequisites
- **Python 3.10, 3.11, 3.12, or 3.13** (64-bit).
- `pip` package manager.
- Git.

---

## 3. Automated One-Step Installation

The repository provides automated installation scripts for each platform that set up a dedicated virtual environment, install dependencies, configure non-elevated user autostart services, run pre-flight diagnostics, and write client configurations.

### A. Windows Installation
Run from PowerShell as a standard user:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\scripts\install_windows.ps1 -Client antigravity
```
*Options:*
- `-Client <antigravity|codex|claude|generic>`: Configures your target AI agent.
- `-HttpPort <port>`: Port for HTTP / SSE transport (default: `8000`).
- `-SkipVenv`: Use the current Python environment instead of creating `.venv`.
- `-SkipBridgeAutostart`: Skip adding the Windows Host Bridge to user startup.

### B. Linux Installation
Run from Bash as a standard user:
```bash
chmod +x scripts/install_linux.sh scripts/uninstall_linux.sh
./scripts/install_linux.sh antigravity 8000
```
*What this does:*
1. Creates a Python virtual environment at `.venv/`.
2. Installs dependencies and package in editable mode.
3. Installs a non-elevated systemd user service (`~/.config/systemd/user/vmware-mcp.service`) and desktop entry (`~/.local/share/applications/vmware-mcp.desktop`).
4. Runs `vmware-mcp doctor` diagnostics.
5. Configures your AI agent client.

### C. macOS Installation (VMware Fusion)
Run from Terminal as a standard user:
```bash
chmod +x scripts/install_macos.sh scripts/uninstall_macos.sh
./scripts/install_macos.sh antigravity 8000
```
*What this does:*
1. Inspects host architecture (Apple Silicon ARM64 vs Intel x86_64).
2. Verifies `/Applications/VMware Fusion.app` and extracts bundle metadata.
3. Installs a non-elevated LaunchAgent (`~/Library/LaunchAgents/com.vmware.mcp.plist`).
4. Provides step-by-step TCC privacy guidance for Accessibility and Screen Recording.
5. Runs `vmware-mcp doctor` and configures your AI agent client.

---

## 4. Manual Installation & Virtual Environment

If you prefer manual installation:

```bash
# 1. Clone repository
git clone https://github.com/your-org/VMware_MCP.git
cd VMware_MCP

# 2. Create virtual environment
python -m venv .venv

# 3. Activate virtual environment
# On Windows:
.venv\Scripts\Activate.ps1
# On Linux / macOS:
source .venv/bin/activate

# 4. Upgrade packaging tools and install
pip install --upgrade pip setuptools wheel
pip install -e .

# (Optional: install development/testing dependencies)
pip install -e ".[dev]"
```

---

## 5. Pre-Flight Health Diagnostics (`doctor`)

The server includes a built-in cross-platform diagnostic engine that inspects the host environment, hypervisor detection, CLI binaries, services, and display server permissions:

```bash
# Human-readable terminal output:
vmware-mcp doctor

# Machine-readable JSON output (for automated CI/scripts):
vmware-mcp doctor --json
```

### Diagnostic Scope:
- **Host OS**: Platform name, kernel release, CPU ISA, Apple Silicon verification.
- **Python**: Version check (>= 3.10), virtual environment detection, core package imports (`mcp`, `pydantic`).
- **Hypervisor**: Discovers install directory (`Workstation` or `Fusion`), derives version & build number.
- **Binaries**: Inspects critical tools (`vmrun`, `vmcli`, `vmrest`, `vmware-vdiskmanager`, `dictTool`).
- **Host Services**: Checks background daemon statuses (`systemd` units on Linux, Win32 services on Windows, `launchctl` on macOS).
- **GUI Automation**:
  - Windows: Verifies interactive session (Session != 0) and desktop unlock status.
  - Linux: Detects X11 vs Wayland, checks `xdotool` / `ydotool` / `grim` / `maim`.
  - macOS: Verifies Aqua session, checks Accessibility and Screen Recording (TCC) permissions, checks `cliclick`.
- **Docker Companion**: Verifies Docker daemon status and companion pairing token configuration.

---

## 6. AI MCP Client Configuration Generator

Universal VMware MCP can automatically generate and write verified client configurations:

```bash
# Display configuration for Google Antigravity (stdio):
vmware-mcp config-client --client antigravity --transport stdio

# Write configuration directly to Antigravity config file (~/.antigravity/mcp_config.json):
vmware-mcp config-client --client antigravity --transport stdio --write

# Generate Streamable HTTP / SSE configuration for Claude Desktop:
vmware-mcp config-client --client claude --transport http --port 8000 --write

# Generate configuration for OpenAI Codex:
vmware-mcp config-client --client codex --transport stdio --write

# Generate generic JSON-RPC configuration manifest:
vmware-mcp config-client --client generic --transport stdio
```

The generator safely merges new configurations into existing client JSON files without overwriting other configured MCP servers.

---

## 7. Background User Services

To run the MCP server as a continuous local background daemon on HTTP (Port 8000):

### Install User Service:
```bash
vmware-mcp install-service --transport http --port 8000
```
- **Linux**: Creates and activates `~/.config/systemd/user/vmware-mcp.service`.
- **macOS**: Creates and loads `~/Library/LaunchAgents/com.vmware.mcp.plist`.
- **Windows**: Creates startup launcher in `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\`.

### Uninstall User Service:
```bash
vmware-mcp uninstall-service
```

---

## 8. Docker Deployment

When deploying inside Docker, the container provides full headless hypervisor control and routes host-specific or GUI operations to the host's native companion:

```bash
# 1. Start Host Bridge on the host (Windows / Linux / macOS):
python -m vmware_mcp.bridge.daemon

# 2. Build and launch Docker container:
docker compose up -d

# 3. Verify container health:
docker compose ps
curl http://127.0.0.1:8000/health
```

> [!CAUTION]
> Docker containers cannot directly access host window managers (DWM, X11, Wayland, Aqua). Desktop GUI automation requires the Host Bridge running in the user's interactive desktop session.

---

## 9. Building Standalone Executables

To compile standalone binaries without requiring an installed Python runtime:

```bash
# Build both server and bridge (Windows):
python scripts/build_standalone.py --target all

# Outputs:
#   dist/vmware-mcp.exe (Standalone MCP server)
#   dist/vmware-host-bridge.exe (Standalone Windows Host Bridge)
```

---

## 10. Uninstallation & Upgrades

### Clean Uninstallation
```powershell
# Windows:
.\scripts\uninstall_windows.ps1 -RemoveVenv

# Linux:
./scripts/uninstall_linux.sh --remove-venv

# macOS:
./scripts/uninstall_macos.sh --remove-venv
```

### Upgrading to Latest Release
```bash
git pull origin main
pip install -e . --upgrade
vmware-mcp doctor
```
