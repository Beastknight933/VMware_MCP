# Universal VMware Workstation Model Context Protocol (MCP) Server

[![Architecture](https://img.shields.io/badge/Architecture-Modular%20Multi--Engine-blue.svg)](ARCHITECTURE.md)
[![Compatibility](https://img.shields.io/badge/Target-VMware%20Workstation%2025H2-green.svg)](COMPATIBILITY.md)
[![Protocol](https://img.shields.io/badge/Protocol-Model%20Context%20Protocol%20(MCP)-orange.svg)](API_REFERENCE.md)
[![Tests](https://img.shields.io/badge/Tests-141%20Passing-brightgreen.svg)](tests/)
[![Tools](https://img.shields.io/badge/Tools-131%20Exposed-purple.svg)](API_REFERENCE.md)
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

# Or run automated test suite (141 tests passing)
python -m pytest -v
```

Full setup instructions, prerequisites, and client configurations are detailed in [INSTALLATION.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/INSTALLATION.md) and [CONFIGURATION.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/CONFIGURATION.md).

---

## 🛠️ Implemented Subsystems (131 Tools)

### 1. Foundational Discovery & Diagnostics (Phase 1 - 7 Tools)
- `vmware_health`: Full health inspection of installation, essential services, binaries, and WHP coexistence.
- `vmware_detect_installation`: Inspects Windows Registry and filesystem to resolve VMware Workstation install directory and binaries.
- `vmware_get_version`: Queries hypervisor product version (25.0.1), build number (25219725), and series (25H2).
- `vmware_get_capabilities`: Reports available engines (`dictTool`, `vmcli`, `vmrun`, `vdiskmanager`, `vmss2core`, `mkisofs`).
- `vmware_list_services`: Live state of VMware services (`VMAuthdService`, `VMnetDHCP`, `VMware NAT Service`, etc.).
- `vmware_get_host_information`: Host platform metrics, WHP mode, and active running VMs.
- `vmware_get_diagnostics`: Aggregated diagnostic state, audit log size, and system recommendations.

### 2. VM Lifecycle, Provisioning & Snapshots (Phase 2 - 23 Tools)
- **Lifecycle & Execution**: `vm_power_on`, `vm_power_off`, `vm_restart`, `vm_suspend`, `vm_resume`, `vm_pause`, `vm_unpause`, `vm_open_gui`, `vm_close_gui`.
- **Inventory & Inspection**: `vm_list`, `vm_get_info`, `vm_get_state`, `vm_get_config`, `vm_register`, `vm_unregister`.
- **Provisioning**: `vm_create` (Hardware Version 22), `vm_clone` (full and linked clones), `vm_delete` (with confirmation token safety).
- **Snapshot Management**: `vm_snapshot_list`, `vm_snapshot_create`, `vm_snapshot_revert`, `vm_snapshot_delete`, `vm_snapshot_rename`.

### 3. Virtual Hardware & VMX Configuration Management (Phase 3 - 33 Tools)
- **Compute & Memory**: `hw_get_cpu`, `hw_set_cpu`, `hw_get_memory`, `hw_set_memory`.
- **Firmware & Compatibility**: `hw_get_firmware`, `hw_set_firmware`, `hw_get_compatibility`, `hw_set_compatibility`.
- **Storage & Disks**: `hw_list_controllers`, `hw_set_controller`, `hw_list_disks`, `hw_attach_disk`, `hw_detach_disk`, `hw_create_and_attach_disk`, `hw_expand_disk`.
- **Optical Media & Floppy**: `hw_list_optical_drives`, `hw_attach_iso`, `hw_eject_iso`, `hw_configure_floppy`.
- **Virtual Networking**: `hw_list_network_adapters`, `hw_set_network_adapter`, `hw_remove_network_adapter`.
- **Display & Audio**: `hw_get_display`, `hw_set_display`, `hw_configure_sound`.
- **Peripherals & Shared Folders**: `hw_configure_usb`, `hw_configure_serial`, `hw_configure_parallel`, `hw_list_shared_folders`, `hw_configure_shared_folder`, `hw_remove_shared_folder`.
- **Direct VMX Mutation**: `vm_set_config_entry`, `vm_remove_config_entry` (atomic updates via native `dictTool.exe` with automatic backup and post-verification).

### 4. In-Guest Operating System Automation (Phase 4 - 25 Tools)
- **Readiness & Diagnostics**: `guest_check_readiness` (diagnoses VMware Tools, IP, SSH, WinRM, and missing prerequisites).
- **Encrypted Credential Profiles**: `guest_set_credential` (AES-128-CBC Fernet encryption, strictly isolated from host), `guest_list_credentials` (redacted), `guest_remove_credential`.
- **Command & Script Execution**: `guest_exec` (Linux and Windows, working dir, arguments, captured stdout/stderr, exit code), `guest_exec_script` (multi-line scripts).
- **Process Supervision**: `guest_start_process` (asynchronous background execution), `guest_poll_process` (job polling), `guest_list_processes` (PID, owner, cmdline), `guest_kill_process`.
- **Filesystem & Transfers**: `guest_copy_to`, `guest_copy_from`, `guest_read_file`, `guest_write_file`, `guest_list_directory`, `guest_create_directory`, `guest_delete_file`, `guest_delete_directory`.
- **System Administration**: `guest_get_os_info`, `guest_get_ip_address`, `guest_get_disk_usage`, `guest_list_users`, `guest_list_services`.
- **VMware Tools Management**: `guest_tools_status`, `guest_tools_install`.

### 5. GUI, Display & Input Automation (Phase 5 - 14 Tools)
- **Screen Capture & Multimodal Vision**: `gui_capture_screenshot` (headless MKS framebuffer capture emitting direct base64 PNG content blocks for agent vision; works at BIOS/UEFI, GRUB, and OS installer).
- **Display Inspection**: `gui_get_display_state` (inspects resolution, window handles, VNC status, and available capture backends).
- **Virtual Keyboard Automation**: `gui_send_key` (USB HID scancodes), `gui_send_key_combination` (modifiers `ctrl`, `shift`, `alt`, `gui`), `gui_type_text` (automated character sequence injection).
- **Mouse Control**: `gui_move_mouse`, `gui_click` (left/right/middle), `gui_double_click`, `gui_scroll` (targets Win32 `MKSEmbedded` viewport with client coordinate validation).
- **Resolution & Window Management**: `gui_set_resolution` (dynamic hypervisor resolution adjustment via `vmcli`), `gui_set_window_mode` (fullscreen/windowed toggling).
- **Clipboard & Remote RFB**: `gui_get_clipboard`, `gui_set_clipboard` (host-guest clipboard synchronization), `gui_configure_vnc` (native headless RFB server configuration in VMX).

### 6. Networking, Storage & Automated Installation (Phase 6 - 19 Tools)
- **Virtual Networking Management**: `net_list_vmnets` (discovers VMnet0-19 topologies, subnets, DHCP, host adapters), `net_list_dhcp_leases` (real-time IP/MAC/hostname lease tracking), `net_list_port_forwarding`, `net_add_port_forwarding`, `net_remove_port_forwarding` (NAT `vmnetnat.conf` TCP/UDP rules), `net_test_connectivity`, `net_test_vm_connectivity` (ICMP ping & multi-port TCP handshakes), `net_troubleshoot` (comprehensive network health audit).
- **Storage & VMDK Chain Auditing**: `storage_discover_disks` (folder scanner with extent slice filtering), `storage_inspect_vmdk` (CID, parentCID, extents, ddb geometry, adapter), `storage_create_disk`, `storage_expand_disk`, `storage_convert_disk` (via native `vmware-vdiskmanager`), `storage_check_disk` (consistency `-R` and chain `-e` checks), `storage_validate_chain` (snapshot delta CID continuity validation with child dependency safety gates), `storage_discover_isos`, `storage_inspect_iso` (ISO 9660 volume descriptor check and VM mount correlation).
- **Automated OS Installation**: `install_automated_os` (reusable end-to-end unattended installer pipeline for Ubuntu, Debian, Fedora, CachyOS/Arch, and Windows 11/Server), `install_generate_unattended_config` (synthesizes `autounattend.xml`, `preseed.cfg`, `ks.cfg`, `user-data` and packages into pure-Python 1.44MB FAT12 virtual floppy images).

### 7. Autonomous Workflow Engine & Deep Diagnostics (Phase 7 - 10 Tools)
- **Autonomous Multi-Step Workflows**:
  - `workflow_clone_and_reconfigure`: Clones a VM and applies compute, memory, and virtual network topology reconfigurations with postcondition assertions.
  - `workflow_run_in_guest_and_collect`: Powers on VM, executes command inside guest, and transfers resulting artifact back to host.
  - `workflow_safe_guest_mutate`: Automated safety snapshot creation before in-guest command, verified execution, and automatic rollback on non-zero exit code.
  - `workflow_install_guest_software`: Auto-detects guest package manager (apt, dnf, pacman, winget) and installs packages under snapshot protection.
  - `workflow_recover_failed_install`: Cleans up interrupted or corrupt installations, purges stale `.lck` directories, and resets virtual media.
- **Deep Hypervisor Diagnostics & Health Auditing**:
  - `diagnose_vm_logs`: Parses and classifies errors/warnings in `vmware.log` / `mksSandbox.log`, identifies WHP/Hyper-V coexistence mode, and emits remediations.
  - `diagnose_inspect_vm_folder`: Explains every file in a VM bundle, detects orphaned locks, and measures disk consumption.
  - `diagnose_full_vm_report`: Consolidated audit synthesizing VMX, hardware, storage chains, networking, folder hygiene, and logs into a health rating (`HEALTHY`, `DEGRADED`, `CRITICAL`).
  - `diagnose_vm_network`: Diagnoses why a VM cannot access the internet (boot connectivity flags, host DHCP/NAT services, DHCP leases).
  - `diagnose_host_virtualization`: Audits host platform Hyper-V state, WHP coexistence, VMware services, and disk free space on storage volumes.

---

## 🔒 Security & Hardening Guarantees (Phase 8 Production Hardening)
- **Granular Privilege Separation**: Operation classification (`READ`, `MUTATE`, `DESTRUCTIVE`) enforced at internal engine level.
- **Global Read-Only Mode**: Instant locking of all hypervisor mutations while permitting planning dry-runs (`dry_run=True`).
- **Destructive Operation Confirmation**: Mandatory confirmation token verification prevents accidental VM and snapshot deletion.
- **PathGuard Confinement**: Strict boundary verification, null-byte poison detection, and defense against legacy Windows DOS device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`).
- **Critical Root Protection**: Impossible to accidentally delete host roots (`C:\`, `C:\Windows`, user profiles, `Documents`, `Desktop`).
- **Command Injection Immunity**: Subprocesses spawned exclusively via argument vectors (`List[str]`) with `shell=False`.
- **Host Binary Whitelisting**: `HostGuard` blocks arbitrary execution of unwhitelisted host binaries.
- **Encrypted In-Guest Credential Vault**: Machine-bound AES-GCM encryption for stored guest OS passwords.
- **Automated Secret Scrubbing**: `SecretRedactor` recursively redacts credentials, private keys, and tokens from all logs, tool returns, and audit entries.

---

## 📚 Complete Project Documentation

1. [INSTALLATION.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/INSTALLATION.md) - Complete Windows host installation guide, prerequisites, virtual environments, and verification commands.
2. [CONFIGURATION.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/CONFIGURATION.md) - Exhaustive environment variables guide, operational modes, and security configurations.
3. [SECURITY.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/SECURITY.md) - Multi-layered threat model, defense-in-depth architecture, and security hardening specifications.
4. [TOOL_CATALOG.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/TOOL_CATALOG.md) - Authoritative catalog of all 131 exposed MCP tools with parameter schemas and descriptions.
5. [TROUBLESHOOTING.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/TROUBLESHOOTING.md) - Practical diagnosis and remediation for Hyper-V/WHP, lock collisions, DHCP leases, and permissions.
6. [TEST_REPORT.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/TEST_REPORT.md) - Formal test report documenting 141 passing tests against VMware Workstation Pro 25H2.
7. [ARCHITECTURE.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/ARCHITECTURE.md) - System architecture, multi-engine design, Mermaid sequence diagrams, state machines, and verification protocol.
8. [CAPABILITY_MATRIX.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/CAPABILITY_MATRIX.md) - Empirical matrix mapping 72 VMware operations across REST, CLI, VMX, Guest, Host, and GUI layers.
9. [API_REFERENCE.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/API_REFERENCE.md) - Complete JSON Schema specification of all 131 exposed MCP tools.
10. [COMPATIBILITY.md](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/COMPATIBILITY.md) - Deep comparative analysis of VMware Workstation 25H2 vs 26H1, Hyper-V/WHP coexistence, and Linux guest support.
11. Client Configurations:
    - [Antigravity Client Config](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/clients/antigravity.json)
    - [Claude Code Config](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/clients/claude_code.json)
    - [OpenAI Codex Config](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/clients/codex.json)
    - [Generic MCP Config](file:///c:/Users/gaumi/Documents/GitHub/VMware_MCP/clients/generic_mcp.json)
