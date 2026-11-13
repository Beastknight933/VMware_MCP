# SYSTEM ARCHITECTURE: UNIVERSAL VMWARE WORKSTATION MCP

This document details the modular system architecture for the **Universal VMware Workstation Model Context Protocol (MCP) Server**. It specifies the internal components, subsystem boundaries, data flow pipelines, verification engines, and security boundaries designed for VMware Workstation Pro 25H2 on Windows hosts.

---

## 1. High-Level Architectural Blueprint

The platform is designed around strict separation of concerns, ensuring that client LLM agents (Antigravity, Claude Code, OpenAI Codex, or any standard MCP client) interact with an elegant, context-optimized tool surface, while the underlying execution layers dynamically orchestrate the optimal VMware interface (`dictTool`, `vmcli`, `vmrun`, `vmrest`, `vmware-vdiskmanager`, direct VMX parsing, or host network sniffing).

```mermaid
flowchart TD
    subgraph Client_Layer ["MCP Client Layer (Agnostic)"]
        Client["AI Agent / MCP Client<br/>(Antigravity, Codex, Claude Code, etc.)"]
    end

    subgraph Server_Boundary ["Universal VMware MCP Platform"]
        MCP_Core["Central MCP Server Engine<br/>(JSON-RPC 2.0 / stdio / SSE Transports)"]
        
        subgraph Orchestration ["Orchestration & Assurance Layer"]
            Workflow["Workflow Execution Engine<br/>(Composite Multi-Stage Pipelines)"]
            Verification["Operation Verification Engine<br/>(Pre-flight, Post-Verification & Rollback)"]
            Audit["Audit Logging & Security Boundary<br/>(Structured JSON Audit Log)"]
        end

        subgraph Core_Engines ["Specialized Hypervisor Engines"]
            Discovery["Capability Discovery Engine<br/>(Path, Registry, Services, WHP)"]
            ExecEngine["Command Execution Engine<br/>(Async Process Runner, Concurrency, Timeouts)"]
            ConfigEngine["Configuration & VMX Engine<br/>(dictTool, Inventory, VMX Parser)"]
            DiskEngine["Virtual Disk Engine<br/>(vmware-vdiskmanager, mkisofs ISO Builder)"]
            NetEngine["Virtual Network Engine<br/>(vmnetdhcp.leases Parser, NAT Manager)"]
            GuestEngine["Guest Interaction Engine<br/>(VMware Tools / VIX Script Runner)"]
            MKSEngine["MKS & GUI Engine<br/>(vmcli MKS Screenshot, Key Injection, VNC)"]
            DiagEngine["Diagnostics & Forensics Engine<br/>(vmss2core, Lockfile & vmware.log Parser)"]
        end
    end

    subgraph VMware_Host ["Host Virtualization & System Layer"]
        B_CLI["VMware CLI Utilities<br/>(vmcli, vmrun, dictTool, vdiskmanager)"]
        B_REST["VMware REST Daemon<br/>(vmrest.exe - Port 8697)"]
        B_FILES["VMware Filesystem Artifacts<br/>(.vmx, .vmdk, inventory.vmls, vmnetdhcp.leases)"]
        B_SERVICES["Windows Host Services<br/>(VMAuthd, VMnetDHCP, VMware NAT, Hyper-V/WHP)"]
        G_RUNNING["Active Guest Virtual Machine<br/>(vmware-vmx.exe, open-vm-tools / vmtoolsd)"]
    end

    Client <-->|MCP Protocol / JSON-RPC| MCP_Core
    MCP_Core --> Workflow
    Workflow --> Verification
    Workflow --> Audit
    Verification --> Core_Engines
    
    Discovery --> B_SERVICES
    Discovery --> B_CLI
    ExecEngine --> B_CLI
    ConfigEngine --> B_FILES
    ConfigEngine --> B_CLI
    DiskEngine --> B_CLI
    NetEngine --> B_FILES
    NetEngine --> B_REST
    GuestEngine --> B_CLI
    MKSEngine --> B_CLI
    MKSEngine --> G_RUNNING
    DiagEngine --> B_FILES
    DiagEngine --> B_CLI
```

---

## 2. Detailed Subsystem Specifications

### 2.1 Central MCP Server Core (`mcp-core`)
- **Protocol Standards**: Compliant with Model Context Protocol (MCP) Specification (Draft 2024-11-05 / standard spec).
- **Transports**: Standard I/O (`stdio`) as primary local transport; optional Server-Sent Events (`SSE`) / HTTP for remote daemon mode.
- **Independence Guarantee**: Zero dependency on vendor-specific agent frameworks (LangChain, LlamaIndex, Google GenAI SDK, Anthropic SDK). Standard JSON Schema definitions for all tools, resources, and prompts.
- **Context-Preserving Surface**: Exposes 22 high-leverage tools divided into cohesive domains (Lifecycle, Config, Disk, Network, Guest, GUI/MKS, Diagnostics, Workflows), preventing LLM token bloating and tool-selection hallucinations.

### 2.2 Capability Discovery Engine (`discovery-engine`)
Before any operation executes, the Discovery Engine conducts a deterministic environment audit:
1. **Binary Locator**: Inspects `HKLM:\SOFTWARE\WOW6432Node\VMware, Inc.\VMware Workstation\InstallPath`, system `PATH`, and standard paths to resolve absolute paths for `vmrun`, `vmcli`, `dictTool`, `vmrest`, `vmware-vdiskmanager`, `vmss2core`, `mkisofs`, and `7za`.
2. **Version Pinning**: Queries product version and file version (verifying 25H2 build 25219725).
3. **Hyper-V / WHP Coexistence**: Detects active Microsoft virtualization services (`vmms`, `vmcompute`) and checks if VMware is operating over Windows Hypervisor Platform (WHP).
4. **Service Health**: Assesses the running status of `VMAuthdService`, `VMnetDHCP`, and `VMware NAT Service`.
5. **Inventory Mapping**: Reads `%APPDATA%\VMware\inventory.vmls` and maps all known VMs, display names, and VMX locations.

### 2.3 Command Execution Engine (`exec-engine`)
1. **Asynchronous Process Execution**: Wraps native Windows process execution (`CreateProcess` / PowerShell) without blocking server event loops.
2. **Deterministic Timeouts & Process Tree Killing**: Protects against hung hypervisor operations. If `vmrun` or `vmcli` fails to return within the allotted timeout (default 30s; configurable per tool), the execution engine forcefully terminates the process tree.
3. **Concurrency Locks**: Per-VM mutual exclusion lock prevents conflicting operations (e.g., executing a power-off and snapshot creation on the same VMX concurrently).
4. **Output Sanitization**: Captures and separates `stdout` and `stderr`, sanitizing ANSI escapes and isolating error messages.

### 2.4 Configuration & VMX Engine (`config-engine`)
Modifying VMX files is one of the highest risk areas in hypervisor automation:
1. **Native `dictTool` Integration**: Utilizes Workstation 25H2's native `dictTool.exe` to query, add, update, and remove key-value pairs without risking syntax errors.
2. **State Guard**: Checks power state before any direct file operation. Direct VMX edits are strictly prevented while a VM is running (which would cause VMware to overwrite the configuration on power-down).
3. **Atomic Backups**: Whenever a direct configuration change occurs, an atomic backup (`.vmx.bak`) is written and verified before the target is updated.
4. **GUI Inventory Sync**: Directly synchronizes `inventory.vmls` using `dictTool` when registering or unregistering virtual machines.

### 2.5 Virtual Disk & Storage Engine (`disk-engine`)
1. **Disk Lifecycle**: Interfaces with `vmware-vdiskmanager.exe` for creating (types 0–4), expanding, shrinking, defragmenting, and converting virtual disks.
2. **Disk Chain Integrity**: Runs consistency checks (`-e`) before snapshot or clone operations to prevent silent corruption.
3. **Provisioning Media Builder**: Uses bundled `mkisofs.exe` to generate cloud-init ISOs (`cidata` volume) or Windows Answer files (`autounattend.xml`), allowing 100% automated OS provisioning without external dependencies.

### 2.6 Virtual Network Engine (`net-engine`)
1. **Multi-Source IP Resolution Pipeline**:
   - *Tier 1 (Passive)*: Inspects `C:\ProgramData\VMware\vmnetdhcp.leases` and correlates the VM's virtual MAC address (`ethernet0.generatedAddress`) with active DHCP lease records. **Works even when VMware Tools is absent or uninstalled.**
   - *Tier 2 (Active)*: Queries `vmrun getGuestIPAddress` or `vmrest /vms/{id}/ip` when VMware Tools is running.
2. **Port Forwarding Management**: Interacts with `vmrest` or parses/updates `C:\ProgramData\VMware\vmnetnat.conf` directly, followed by notifying the NAT service.
3. **Static DHCP Mapping**: Configures fixed MAC-to-IP bindings via REST or `vmnetdhcp.conf`.

### 2.7 Guest Operating System Engine (`guest-engine`)
1. **Authentication Handling**: Accepts guest credentials securely per operation or via a transient vault.
2. **In-Guest Script Execution**: Translates script commands into temporary guest scripts via `vmrun runScriptInGuest` (with `/bin/bash` or `/bin/sh` for Linux; `cmd.exe` or `powershell.exe` for Windows).
3. **Bidirectional File Transfer**: Streams files to and from the guest filesystem via `CopyFileFromHostToGuest` and `CopyFileFromGuestToHost`.
4. **Process Supervision**: Lists processes and handles graceful or forced termination inside the guest.

### 2.8 Screen Capture & MKS GUI Engine (`mks-engine`)
1. **Headless MKS Framebuffer Capture**: Leverages `vmcli.exe "<vmx>" MKS captureScreenshot` to grab PNG screenshots directly from the hypervisor frame buffer without requiring guest OS login or guest credentials.
2. **Virtual Hardware Keystroke Injection**: Leverages `vmcli.exe "<vmx>" MKS sendKeySequence` and `sendKeyEvent` to inject scancodes directly into the virtual keyboard controller (allowing automated interaction with bootloaders, GRUB menus, and BIOS/UEFI setup).
3. **VNC Headless Protocol**: Automates setting `RemoteDisplay.vnc.enabled = "TRUE"` and `RemoteDisplay.vnc.port` in the VMX to expose an RFB framebuffer for real-time visual inspection when MKS is unavailable.

### 2.9 Diagnostics & Forensics Engine (`diag-engine`)
1. **Lockfile Analysis**: Detects `.lck` directories in the VM folder, parses lock ownership, and safely cleans stale locks after host crashes.
2. **Hypervisor Log Analyzer**: Parses `vmware.log` to identify exact failure reasons (e.g., VT-x disabled in host BIOS, WHP memory allocation failures, unsupported CPU flags, corrupt VMDK descriptors).
3. **Crash Dump Conversion**: Leverages `vmss2core.exe` to convert `.vmss` or `.vmsn` checkpoint files into GDB ELF core files (Linux) or `memory.dmp` (Windows), empowering the LLM to inspect kernel panics.

### 2.10 Workflow Execution Engine (`workflow-engine`)
Composite, multi-step orchestration workflows that collapse dozens of low-level steps into reliable single-turn operations:
- `workflow_provision_linux`: Creates VM -> Creates VMDK -> Generates Cloud-Init ISO -> Attaches ISO -> Powers on -> Polls DHCP leases for IP -> Verifies SSH readiness.
- `workflow_safe_snapshot`: Checks disk chain consistency -> Pauses VM -> Takes snapshot -> Unpauses VM -> Verifies snapshot hierarchy.
- `workflow_clean_teardown`: Graceful guest shutdown (with 60s timeout) -> Fallback hard stop -> Unregisters from inventory -> Purges disk files.

---

## 3. Operation Verification & Assurance Protocol

To eliminate hallucinations and silent failures, every state-changing operation executes within a strict 4-stage lifecycle:

```mermaid
sequenceDiagram
    autonumber
    participant Client as MCP Client / LLM
    participant Core as MCP Server Core
    participant Engine as Subsystem Engine
    participant Verify as Verification Engine
    participant Target as VMware Hypervisor / Host

    Client->>Core: Invoke Tool (e.g., start_vm)
    Core->>Verify: Pre-flight Verification Check
    Note over Verify: 1. Target VMX exists?<br/>2. No stale .lck files?<br/>3. PowerState == off?
    Verify-->>Core: Pre-flight OK
    Core->>Engine: Execute Operation
    Engine->>Target: Dispatch CLI / File Command
    Target-->>Engine: Execution Result & Exit Code
    Engine->>Verify: Post-Execution Verification Check
    Note over Verify: Poll PowerState until 'on'<br/>Verify vmware-vmx.exe running
    Verify-->>Core: Verification Confirmed (State Verified)
    Core->>Client: Return Structured Success Response (with verified state)
```

### 3.1 Pre-Flight Checks
- Validates file paths, disk space, and VM lock status before invoking destructive or power commands.
- Confirms state prerequisites (e.g., disk expansion requires VM to be powered off).

### 3.2 Post-Execution Verification
- Hypervisor commands returning exit code 0 are not trusted blindly.
- The server independently queries the hypervisor state (`vmcli Power query`, `dictTool query`, or DHCP leases) to ensure the state transition actually completed.

### 3.3 Compensation & Rollback
- If an operation fails mid-pipeline during a multi-stage workflow (e.g., ISO injection fails after disk creation), the workflow engine rolls back changes (deleting staged disks or reverting to original configuration backups).

---

## 4. Error Handling Taxonomy

Errors are classified and structured to provide clear, actionable diagnostic data to the AI agent:

```json
{
  "success": false,
  "error": {
    "code": "VM_LOCKED_BY_PROCESS",
    "category": "HYPERVISOR_LOCK",
    "message": "Virtual machine cannot power on because the disk or configuration is locked.",
    "details": {
      "vmx_path": "C:\\Virtual Machines\\Ubuntu\\Ubuntu.vmx",
      "lock_directory": "C:\\Virtual Machines\\Ubuntu\\Ubuntu.vmdk.lck",
      "locking_pid": 29708,
      "process_active": false
    },
    "remediation": "The locking process is no longer running. Execute 'diagnostics_clean_stale_locks' to release the lock safely."
  }
}
```

### Core Error Categories:
1. `HYPERVISOR_LOCK`: Stale or active `.lck` directories.
2. `STATE_CONFLICT`: Operation incompatible with current VM power state.
3. `GUEST_AUTH_FAILURE`: Invalid guest OS username/password.
4. `TOOLS_NOT_RUNNING`: VMware Tools absent or unresponsive.
5. `WHP_HYPERVISOR_CONFLICT`: Host CPU virtualization conflict with Hyper-V.
6. `DISK_CHAIN_CORRUPTED`: Snapshot CID mismatch in VMDK descriptors.
7. `TIMEOUT_EXCEEDED`: Hypervisor or guest command failed to return within deadline.
