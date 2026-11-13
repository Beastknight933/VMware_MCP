# RESEARCH SOURCES & FORENSIC AUDIT

This document records the empirical investigation, binary reverse-engineering, system environment audit, and comparative analysis of existing open-source implementations conducted for the Universal VMware Workstation MCP platform.

---

## 1. Local Host Environment Audit

The host system was inspected on **2026-11-13** to verify the exact build, bitness, service layout, and automation binaries available for VMware Workstation Pro.

### 1.1 Host Operating System
- **OS**: Windows 11 Pro 64-bit (Build 26200.9974)
- **Architecture**: x86_64 / AMD64
- **Hypervisor Coexistence**: Microsoft Hyper-V Virtual Machine Management (`vmms.exe`) and Host Compute Service (`vmcompute.exe`) are active concurrently alongside VMware Workstation using the Windows Hypervisor Platform (WHP) backend.

### 1.2 VMware Workstation Installation
- **Product Name**: VMware Workstation Pro
- **Installed Version**: `25.0.1 build-25219725` (Release 25H2 / 25H2u1)
- **Legal Entity**: Broadcom (Copyright © 1998–2026 Broadcom)
- **Registry Footprint**:
  - `HKLM:\SOFTWARE\WOW6432Node\VMware, Inc.\VMware Workstation`
  - `ProductCode`: `{572A0073-40AE-4866-8138-AE60C3D90EF3}`
  - `InstallPath`: `C:\Program Files (x86)\VMware\VMware Workstation\`
  - `InstallPath64`: `C:\Program Files (x86)\VMware\VMware Workstation\x64\`

---

## 2. Binary Inventory & Capability Inspection

Every key executable within `C:\Program Files (x86)\VMware\VMware Workstation\` was forensically analyzed for command-line options, internal strings, dependencies, and behavioral semantics.

| Executable | Size (Bytes) | Version / Build | Primary Automation Function | Key Discoveries & Limitations |
| :--- | :--- | :--- | :--- | :--- |
| `vmrun.exe` | 546,736 | 1.17.0.25219725 | Classical VIX-based automation CLI | Supports power, snapshot, guest execution, file transfer, and port forwarding. Synchronous, plaintext output, requires guest auth for in-guest operations. |
| `vmcli.exe` | 4,979,632 | 0.1.25219725 | Next-generation structured CLI (YAML) | 16 discrete modules (Chipset, Disk, Ethernet, Guest, HGFS, MKS, Nvme, Power, Sata, Serial, Snapshot, Tools, VM, VMTemplate, VProbes). Outputs clean YAML trees. Capable of headless screenshots without guest credentials. |
| `dictTool.exe` | 554,416 | 25.0.1.25219725 | Native dictionary / VMX configuration editor | Introduced in 25H2. Safely queries, adds, sets, and removes key-value pairs in `.vmx`, `.vmls`, `preferences.ini`, and `config.ini` without string corruptions. |
| `vmrest.exe` | 8,679,856 | 1.3.1 (25219725) | Embedded REST API Server | Provides HTTP JSON API on port 8697 (or custom). Bundles Swagger UI and JSON specs. Lacks snapshot and in-guest script execution endpoints. |
| `vmware-vdiskmanager.exe` | 1,768,880 | build-25219725 | Virtual disk (VMDK) manipulation | Creates, expands, defragments, shrinks, converts disk formats (0–6), repairs sparse disks, and checks chain consistency. |
| `vmss2core.exe` | 841,648 | build-25219725 | Memory dump & checkpoint converter | Converts `.vmss` (suspend) and `.vmsn` (snapshot) checkpoint state files into Linux crash/GDB core dumps or Windows WinDbg (`memory.dmp`). Essential for headless kernel crash diagnostics. |
| `mkisofs.exe` | 435,728 | 2.01-bootcd.ru | ISO-9660 filesystem authoring | Bundled utility capable of generating custom ISO images (cloud-init `cidata`, kickstart, Windows unattended `autounattend.xml`) natively on the Windows host. |
| `7za.exe` | 1,310,128 | 25.01 (x64) | Archive decompression & packing | Bundled 7-Zip standalone engine for OVA/OVF tar extraction and payload staging. |
| `vnetlib64.exe` / `vnetlib.exe` | 1,268,144 | build-25219725 | Virtual network adapter driver interface | Reconfigures, restarts, and controls VMware virtual network adapters, DHCP services, and NAT routing daemons. |
| `vmware.exe` | 2,262,960 | 25.0.1 build-25219725 | Graphical Workstation UI | Win32 application. Flags `-x` (auto-start), `-X` (auto-start fullscreen), `-s key=val` (runtime VMX override), `-q` (exit on poweroff). |
| `vmware-kvm.exe` | 702,384 | 25.0.1 build-25219725 | Dedicated KVM Fullscreen Display | Runs VM in lightweight full-screen KVM mode with hotkey switching, independent of the heavy Workstation UI shell. |
| `vmware-vmx.exe` (x64) | 22,782,896 | build-25219725 | Virtual Machine Hypervisor Engine | The actual core hypervisor process executing the guest. Spawns per-running VM under SYSTEM/Service context. |

---

## 3. Configuration & State Repository Audit

Inspection of persistent host directories revealed exact state structures:

### 3.1 Host Global State (`C:\ProgramData\VMware\`)
- `vmnetdhcp.conf`: ISC DHCP daemon configuration file defining subnet pools, lease times, and static host MAC-to-IP reservations.
- `vmnetdhcp.leases`: Active DHCP lease database in plain text. Provides instant, passive host-level mapping of MAC address to dynamic IP and guest hostname (`client-hostname`), eliminating the requirement for active VMware Tools to discover an IP address.
- `vmnetnat.conf`: Windows NAT daemon configuration containing gateway settings, TCP/UDP timeout tables, and active port forwardings under `[incomingtcp]` and `[incomingudp]`.
- `VMware Workstation\settings.ini` & `config.ini`: Global host hypervisor operational parameters.

### 3.2 User Profile State (`C:\Users\<user>\AppData\Roaming\VMware\`)
- `inventory.vmls`: VMware Workstation graphical inventory index. Uses dictionary format (`vmlist<N>.config`, `vmlist<N>.DisplayName`, `vmlist<N>.UUID`). When registering or unregistering VMs, modifying this file synchronizes the GUI library.
- `preferences.ini`: User-specific GUI layout, window MRUs, ISO file history, and defaults.

---

## 4. Official API & Specification Forensic Audit

### 4.1 REST API Specification (`swagger_WS.json`)
Extracted directly from `C:\Program Files (x86)\VMware\VMware Workstation\swagger.zip` (`json/swagger_WS.json`):
- **Base Path**: `/api`
- **Authentication**: HTTP Basic Auth (configured via `vmrest.exe -C` or stored credentials).
- **Paths Documented**:
  - `/vms`: `GET` (list registered VMs), `POST` (clone existing VM).
  - `/vms/{id}`: `GET` (details: CPU, memory), `PUT` (update CPU/mem), `DELETE` (delete VM).
  - `/vms/{id}/restrictions`: `GET` (query restriction policies).
  - `/vms/registration`: `POST` (register VMX path into REST service).
  - `/vms/{id}/params/{name}`: `GET` (query arbitrary VMX parameter).
  - `/vms/{id}/configparams`: `PUT` (set config parameters).
  - `/vms/{id}/power`: `GET` (current state), `PUT` (operation: `on`, `off`, `shutdown`, `suspend`, `pause`, `unpause`).
  - `/vms/{id}/sharedfolders`: `GET`, `POST`.
  - `/vms/{id}/sharedfolders/{folder id}`: `PUT`, `DELETE`.
  - `/vms/{id}/nic`: `GET`, `POST` (add virtual NIC).
  - `/vms/{id}/nic/{index}`: `PUT`, `DELETE`.
  - `/vms/{id}/ip`: `GET` (guest primary IP address).
  - `/vms/{id}/nicips`: `GET` (all NIC IP addresses).
  - `/vmnets`: `POST` (create virtual network segment).
  - `/vmnet`: `GET` (list virtual switches).
  - `/vmnet/{vmnet}/portforward`: `GET`.
  - `/vmnet/{vmnet}/portforward/{protocol}/{port}`: `PUT`, `DELETE`.
  - `/vmnet/{vmnet}/mactoip`: `GET`.
  - `/vmnet/{vmnet}/mactoip/{mac}`: `PUT` (static DHCP reservation).

### 4.2 VIX API (`vixwrapper-product-config.txt` & `vix.h`)
- VIX library version: Workstation 25.0.1 is mapped to **API Version 19** with IPC type `vmdb`.
- Powers `vmrun.exe`. Communicates with `vmware-vmx.exe` via backdoor I/O ports and VMCI bus.

---

## 5. Comparative Analysis of Existing Implementations

To ensure our Universal MCP server avoids known pitfalls, we investigated four prominent existing projects:

### 5.1 `omichelbraga/vmware-mcp`
- **Stack**: Python + FastMCP.
- **Approach**: Attempts to combine `vmrest`, `vmrun`, and `vmcli`. Exposes over 136 tools.
- **Architectural Strengths**:
  - Broad coverage of VMware binaries.
  - Basic registry autodetection.
- **Critical Weaknesses Identified**:
  - **Tool Sprawl & Token Exhaustion**: Exposing 136+ atomic tools degrades LLM tool-calling performance drastically. Models often select the wrong tool or hallucinate parameters.
  - **Fragile Output Handling**: Raw CLI outputs are passed directly without normalization or structured validation.
  - **No Composite Workflows**: Forces the agent to orchestrate multi-step tasks (e.g. create -> configure -> attach ISO -> power on -> poll IP) manually across dozens of turns.
  - **Incomplete Error Diagnosis**: Generic CLI failures leave the LLM blind when a VM fails to start due to lock files (`.lck`) or Hyper-V conflicts.

### 5.2 `cyberedgit/vmware-mcp-server`
- **Stack**: TypeScript / Node.js.
- **Approach**: Pure REST API wrapper around `vmrest.exe`.
- **Architectural Strengths**:
  - Clean HTTP JSON communication, predictable schema.
- **Critical Weaknesses Identified**:
  - **Inherent REST Incompleteness**: `vmrest` does not support snapshots, guest process execution, guest script execution, disk manipulation, or screenshots.
  - **Daemon Dependency**: Completely breaks if `vmrest.exe` is not manually configured and running as a service.
  - **Cannot Create VMs from ISO**: Cannot create new disks or set boot firmware.

### 5.3 `havu0/vmware-mcp`
- **Stack**: TypeScript.
- **Approach**: Pure `vmrun.exe` wrapper exposing ~32 tools.
- **Architectural Strengths**:
  - No background daemon required; direct binary execution.
  - Good coverage of guest OS commands (`runProgramInGuest`, `copyFile`).
- **Critical Weaknesses Identified**:
  - **No Fine-Grained Hardware Editing**: Cannot modify CPU sockets, RAM, NVMe controllers, or VMX parameters without cloning.
  - **Brittle String Parsing**: Relies on string splitting of `vmrun list` and `listSnapshots`.
  - **No Headless GUI Interaction**: Screen capture fails if guest tools are unauthenticated or uninstalled.

### 5.4 `T-R-I-T-E-J/vmware-mcp`
- **Stack**: Go / Python hybrid.
- **Approach**: Geared towards unattended fleet management and lab automation.
- **Architectural Strengths**:
  - Strong unattended installation concepts (kickstart / autounattend).
- **Critical Weaknesses Identified**:
  - Rigid, opinionated lab setup; not designed as a general-purpose MCP server.
  - High external dependencies (requires separate provisioning agents).

---

## 6. Synthesis: The Universal VMware MCP Design Mandate

From this forensic investigation, the requirements for our platform are clear:
1. **Multi-Engine Orchestration**: No single interface is sufficient. The platform must intelligently select between `dictTool`, `vmcli`, `vmrun`, `vmrest`, `vmware-vdiskmanager`, direct VMX parsing, and host inspection based on availability and operational safety.
2. **Context-Optimized Tool Surface**: Rather than dumping 130+ fragmented tools onto the LLM, group capabilities into high-leverage domains with consistent structured interfaces.
3. **Passive + Active Verification**: Always verify operations through independent state queries (e.g., confirming a power state via `vmcli Power query` or `dictTool`, checking `vmnetdhcp.leases` for IP address resolution).
4. **Resilient Headless Diagnostics**: When an operation fails, inspect `.lck` directories, parse `vmware.log`, evaluate Hyper-V/WHP coexistence, and surface actionable root causes rather than opaque exit codes.
