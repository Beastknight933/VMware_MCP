# Universal VMware Workstation Model Context Protocol (MCP) Server

[![Architecture](https://img.shields.io/badge/Architecture-Modular%20Multi--Engine-blue.svg)](ARCHITECTURE.md)
[![Compatibility](https://img.shields.io/badge/Target-VMware%20Workstation%2025H2-green.svg)](COMPATIBILITY.md)
[![Protocol](https://img.shields.io/badge/Protocol-Model%20Context%20Protocol%20(MCP)-orange.svg)](API_REFERENCE.md)
[![Tests](https://img.shields.io/badge/Tests-72%20Passing-brightgreen.svg)](tests/)
[![Tools](https://img.shields.io/badge/Tools-63%20Exposed-purple.svg)](API_REFERENCE.md)
[![License](https://img.shields.io/badge/License-Apache%202.0-lightgrey.svg)](LICENSE)

A comprehensive, client-independent, production-grade Model Context Protocol (MCP) server providing deep hypervisor control, automated provisioning, virtual hardware configuration, guest OS operations, and diagnostics for **VMware Workstation Pro 25H2** on Windows hosts.

Designed for complete autonomy across AI agents, including **Google Antigravity**, **OpenAI Codex**, **Claude Code**, and any standard MCP-compliant assistant.

---

## 🚀 Quick Start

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

# Or run automated test suite (72 tests passing)
python -m pytest -v
```

Full setup instructions for Windows, environment variables, and client configs (Antigravity, Claude, Codex) are in [WINDOWS_SETUP.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/WINDOWS_SETUP.md).

---

## 🛠️ Implemented Subsystems (63 Tools)

### 1. Foundational Discovery & Diagnostics (Phase 1)
- `vmware_health`: Full health inspection of installation, essential services, binaries, and WHP coexistence.
- `vmware_detect_installation`: Inspects Windows Registry and filesystem to resolve VMware Workstation install directory and binaries.
- `vmware_get_version`: Queries hypervisor product version (25.0.1), build number (25219725), and series (25H2).
- `vmware_get_capabilities`: Reports available engines (`dictTool`, `vmcli`, `vmrun`, `vdiskmanager`, `vmss2core`, `mkisofs`).
- `vmware_list_services`: Live state of VMware services (`VMAuthdService`, `VMnetDHCP`, `VMware NAT Service`, etc.).
- `vmware_get_host_information`: Host platform metrics, WHP mode, and active running VMs.
- `vmware_get_diagnostics`: Aggregated diagnostic state, audit log size, and system recommendations.

### 2. VM Lifecycle, Provisioning & Snapshots (Phase 2)
- **Lifecycle & Execution**: `vm_power_on`, `vm_power_off`, `vm_restart`, `vm_suspend`, `vm_resume`, `vm_pause`, `vm_unpause`, `vm_open_gui`, `vm_close_gui`.
- **Inventory & Inspection**: `vm_list`, `vm_get_info`, `vm_get_state`, `vm_get_config`, `vm_register`, `vm_unregister`.
- **Provisioning**: `vm_create` (Hardware Version 22), `vm_clone` (full and linked clones), `vm_delete` (with confirmation token safety).
- **Snapshot Management**: `vm_snapshot_list`, `vm_snapshot_create`, `vm_snapshot_revert`, `vm_snapshot_delete`, `vm_snapshot_rename`.

### 3. Virtual Hardware & VMX Configuration Management (Phase 3)
- **Compute & Memory**: `hw_get_cpu`, `hw_set_cpu`, `hw_get_memory`, `hw_set_memory`.
- **Firmware & Compatibility**: `hw_get_firmware`, `hw_set_firmware`, `hw_get_compatibility`, `hw_set_compatibility`.
- **Storage & Disks**: `hw_list_controllers`, `hw_set_controller`, `hw_list_disks`, `hw_attach_disk`, `hw_detach_disk`, `hw_create_and_attach_disk`, `hw_expand_disk`.
- **Optical Media & Floppy**: `hw_list_optical_drives`, `hw_attach_iso`, `hw_eject_iso`, `hw_configure_floppy`.
- **Virtual Networking**: `hw_list_network_adapters`, `hw_set_network_adapter`, `hw_remove_network_adapter`.
- **Display & Audio**: `hw_get_display`, `hw_set_display`, `hw_configure_sound`.
- **Peripherals & Shared Folders**: `hw_configure_usb`, `hw_configure_serial`, `hw_configure_parallel`, `hw_list_shared_folders`, `hw_configure_shared_folder`, `hw_remove_shared_folder`.
- **Direct VMX Mutation**: `vm_set_config_entry`, `vm_remove_config_entry` (atomic updates via native `dictTool.exe` with automatic backup and post-verification).

---

## 🔒 Configuration Engine Guarantees
- **Never Blindly Rewrites**: Uses VMware 25H2 `dictTool.exe` as a first-class mutation engine, preserving unrelated lines, casing, and format.
- **Power-State Validation**: Rejects offline-only key modifications (such as firmware, controller virtual device, SCSI changes) while the VM is running.
- **Hot-Add Validation**: Enforces VMware Workstation hot-add rules (requires `vcpu.hotadd` / `mem.hotadd`; disallows unsupported hot-reduction).
- **Dry-Run Mode**: Every hardware modification tool supports `dry_run=True`, generating a detailed structured diff preview (`ChangePreviewResult`) without disk writes.
- **Automatic Backups**: Creates timestamped backups in `<vm_folder>/backups/` before any applied modification.

---

## 📚 Architectural & Research Documentation

1. [ARCHITECTURE.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/ARCHITECTURE.md) - System architecture, multi-engine design, Mermaid sequence diagrams, state machines, and verification protocol.
2. [CAPABILITY_MATRIX.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/CAPABILITY_MATRIX.md) - Exhaustive empirical matrix mapping 72 VMware operations across REST, CLI, VMX, Guest, Host, and GUI layers.
3. [API_REFERENCE.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/API_REFERENCE.md) - Complete JSON Schema specification of all 63 exposed MCP tools.
4. [COMPATIBILITY.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/COMPATIBILITY.md) - Deep comparative analysis of VMware Workstation 25H2 vs 26H1, Hyper-V/WHP coexistence, and Linux guest support.
5. [SECURITY_MODEL.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/SECURITY_MODEL.md) - Privilege separation, path traversal containment, credential hygiene, and structured JSONL audit logging.
6. [IMPLEMENTATION_ROADMAP.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/IMPLEMENTATION_ROADMAP.md) - 7-phase roadmap, milestone gates, and quality assurance framework.
7. [RESEARCH_SOURCES.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/RESEARCH_SOURCES.md) - Forensic inspection of local 25H2 binaries, official Swagger schemas, and critique of existing open-source MCP projects.
8. [WINDOWS_SETUP.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/WINDOWS_SETUP.md) - Detailed installation, configuration, and client integration guide for Windows hosts.
