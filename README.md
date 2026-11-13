# Universal VMware Workstation Model Context Protocol (MCP) Server

[![Architecture](https://img.shields.io/badge/Architecture-Modular%20Multi--Engine-blue.svg)](ARCHITECTURE.md)
[![Compatibility](https://img.shields.io/badge/Target-VMware%20Workstation%2025H2-green.svg)](COMPATIBILITY.md)
[![Protocol](https://img.shields.io/badge/Protocol-Model%20Context%20Protocol%20(MCP)-orange.svg)](API_REFERENCE.md)
[![Tests](https://img.shields.io/badge/Tests-34%20Passing-brightgreen.svg)](tests/)
[![License](https://img.shields.io/badge/License-Apache%202.0-lightgrey.svg)](LICENSE)

A comprehensive, client-independent, production-grade Model Context Protocol (MCP) server providing deep hypervisor control, automated provisioning, guest OS operations, and diagnostics for **VMware Workstation Pro 25H2** on Windows hosts.

Designed for complete autonomy across AI agents, including **Google Antigravity**, **OpenAI Codex**, **Claude Code**, and any standard MCP-compliant assistant.

---

## 🚀 Quick Start (Phase 1 Baseline)

### 1. Prerequisites
- Windows 10 or 11 (64-bit)
- VMware Workstation Pro 25H2 (`25.0.1 build-25219725`) or 26H1
- Python 3.10+ (tested on Python 3.12)

### 2. Install & Run
```powershell
# Install dependencies
python -m pip install -r requirements.txt

# Run server over standard stdio
python -m vmware_mcp

# Or run automated test suite
python -m pytest -v
```

Full setup instructions for Windows, environment variables, and client configs (Antigravity, Claude, Codex) are in [WINDOWS_SETUP.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/WINDOWS_SETUP.md).

---

## 🛠️ Phase 1 Foundational Tools

| Tool Name | Scope | Purpose |
| :--- | :--- | :--- |
| `vmware_health` | Diagnostics | Full health inspection of installation, essential services, binaries, and WHP coexistence. |
| `vmware_detect_installation` | Discovery | Inspects Windows Registry and filesystem to resolve VMware Workstation install directory and binaries. |
| `vmware_get_version` | Discovery | Queries hypervisor product version (25.0.1), build number (25219725), and series (25H2). |
| `vmware_get_capabilities` | Capabilities | Reports available engines (`dictTool`, `vmcli`, `vmrun`, `vdiskmanager`, `vmss2core`, `mkisofs`). |
| `vmware_list_services` | Host Services | Live state of VMware services (`VMAuthdService`, `VMnetDHCP`, `VMware NAT Service`, etc.). |
| `vmware_get_host_information` | System | Host platform metrics, WHP mode, and active running VMs. |
| `vmware_get_diagnostics` | Diagnostics | Aggregated diagnostic state, audit log size, and system recommendations. |

---

## 📚 Architectural & Research Documentation

1. [ARCHITECTURE.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/ARCHITECTURE.md) - System architecture, multi-engine design, Mermaid sequence diagrams, state machines, and verification protocol.
2. [CAPABILITY_MATRIX.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/CAPABILITY_MATRIX.md) - Exhaustive empirical matrix mapping 72 VMware operations across REST, CLI, VMX, Guest, Host, and GUI layers.
3. [API_REFERENCE.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/API_REFERENCE.md) - Complete JSON Schema specification of all exposed MCP tools, resources, and prompts.
4. [COMPATIBILITY.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/COMPATIBILITY.md) - Deep comparative analysis of VMware Workstation 25H2 vs 26H1, Hyper-V/WHP coexistence, and primary Linux guest support.
5. [SECURITY_MODEL.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/SECURITY_MODEL.md) - Privilege separation (Standard User vs Elevated Admin), path traversal containment, credential hygiene, and structured audit logging.
6. [IMPLEMENTATION_ROADMAP.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/IMPLEMENTATION_ROADMAP.md) - Engineering phases, milestone gates, and quality assurance framework.
7. [RESEARCH_SOURCES.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/RESEARCH_SOURCES.md) - Forensic inspection of local 25H2 binaries (`vmrun`, `vmcli`, `dictTool`, `vmrest`, `vdiskmanager`, `vmss2core`), official Swagger schemas, and critique of existing open-source MCP projects.
8. [WINDOWS_SETUP.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/WINDOWS_SETUP.md) - Detailed installation, configuration, and client integration guide for Windows hosts.
