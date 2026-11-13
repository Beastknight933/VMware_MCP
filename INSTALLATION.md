# Universal VMware Workstation MCP - Installation Guide

This guide provides end-to-end installation, prerequisite validation, and environment setup instructions for the **Universal VMware Workstation MCP Server** on Windows hosts running VMware Workstation Pro 25H2.

---

## 1. System Requirements

### Host Operating System
- **Windows 10 64-bit** (Build 19045+) or **Windows 11 64-bit** (Build 22621+).
- Administrator or Standard User with write access to target virtual machine directories and Hypervisor execution rights.

### Hypervisor
- **VMware Workstation Pro 25H2** (Version `25.0.1`, Build `25219725` or later).
- Commercial or Personal Use license applied.
- Standard installation directory:
  `C:\Program Files (x86)\VMware\VMware Workstation\`

### Required VMware CLI Executables
The MCP server automatically detects and leverages the following core hypervisor binaries:
- `vmrun.exe`: Core power lifecycle, snapshot tree management, and guest interaction.
- `vmcli.exe`: Workstation 25H2 native modern CLI (VM creation, hardware manipulation, MKS headless framebuffer screenshots).
- `dictTool.exe`: Atomic VMX dictionary manipulation without file corruption.
- `vmware-vdiskmanager.exe`: Virtual disk (VMDK) creation, expansion, format conversion, and chain defragmentation.
- `vmware.exe`: Main Workstation UI process.

### Python Environment
- **Python 3.10, 3.11, 3.12, or 3.13** (64-bit recommended).
- `pip` package manager installed and upgraded.

---

## 2. Installation Steps

### Step 1: Clone Repository
```powershell
git clone https://github.com/your-org/VMware_MCP.git
cd VMware_MCP
```

### Step 2: Create and Activate Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
*(If running into execution policy restrictions, run: `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process`)*

### Step 3: Upgrade Packaging Tools
```powershell
python -m pip install --upgrade pip setuptools wheel
```

### Step 4: Install Package and Dependencies
Install in editable mode with development and testing dependencies:
```powershell
pip install -e .
```
Or for full development test runner support:
```powershell
pip install -e ".[dev]"
```

---

## 3. Verifying the Installation

### 1. Verify Hypervisor Discovery
Run the server package directly from the command line:
```powershell
python -m vmware_mcp --version
```
Expected output:
```text
Universal VMware Workstation MCP Server v0.1.0
Target Hypervisor: VMware Workstation Pro 25H2 (25.0.1 build 25219725)
Installed Path: C:\Program Files (x86)\VMware\VMware Workstation
Available Tools: 131 registered tools
```

### 2. Run Comprehensive Test Suite
Verify that all 141+ unit, integration, security, and end-to-end tests pass cleanly:
```powershell
python -m pytest
```

---

## 4. Connecting to AI MCP Clients

Pre-built client configuration manifests are provided in the [`clients/`](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/clients) directory.

### A. Google Antigravity
Add the server configuration to your Antigravity agent configuration (`antigravity.json`):
```json
{
  "mcpServers": {
    "vmware-workstation": {
      "command": "python",
      "args": ["-m", "vmware_mcp"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "VMWARE_MCP_LOG_LEVEL": "INFO",
        "VMWARE_MCP_READ_ONLY_MODE": "false",
        "VMWARE_MCP_REQUIRE_CONFIRMATION": "true"
      }
    }
  }
}
```

### B. Claude Code CLI / Claude Desktop
Add to your Claude configuration (`claude.json` or `%APPDATA%\Claude\claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "vmware": {
      "command": "python",
      "args": ["-m", "vmware_mcp"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "VMWARE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

### C. OpenAI Codex / ChatGPT Desktop
Add to your OpenAI Codex / ChatGPT Desktop tool settings:
```json
{
  "mcpServers": {
    "vmware-workstation": {
      "command": "python",
      "args": ["-m", "vmware_mcp"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "VMWARE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

---

## 5. Upgrading & Uninstallation

### Upgrading
```powershell
git pull origin main
pip install -e . --upgrade
```

### Uninstallation
```powershell
pip uninstall universal-vmware-mcp
```
