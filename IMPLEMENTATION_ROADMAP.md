# IMPLEMENTATION ROADMAP: UNIVERSAL VMWARE WORKSTATION MCP

This document outlines the engineering implementation plan, technology stack evaluation, phase breakdown, milestone gates, and quality assurance framework for the **Universal VMware Workstation Model Context Protocol (MCP) Server**.

---

## 1. Technology Stack Selection & Architecture Rationale

To satisfy the core requirement of being completely client-independent (compatible with Google Antigravity, OpenAI Codex, Claude Code, and any standard MCP client), the server stack must be lightweight, reliable, fast, and native to Windows execution environments.

### 1.1 Stack Evaluation

| Criteria | TypeScript / Node.js (Recommended) | Python (FastMCP / AsyncIO) | Go / Rust |
| :--- | :--- | :--- | :--- |
| **Official MCP SDK Support** | **First-class** (`@modelcontextprotocol/sdk`). Complete specification fidelity. | FastMCP / Python MCP SDK available. | Community SDKs; slower spec evolution. |
| **Process Control & Argument Arrays** | Native `child_process.spawn` with explicit `string[]` argument vectors prevents shell injection on Windows. | Requires careful `subprocess.Popen` configuration on Windows. | High performance, but requires compilation per architecture. |
| **Schema Validation & Types** | Strict runtime type validation using `Zod` with zero runtime overhead. | Pydantic v2 (excellent, but higher startup overhead). | Compile-time structs. |
| **Deployment Footprint** | Single bundled executable or standard `npx` package. Fast cold-start (< 150ms). | Python virtual environments and dependency management can drift on Windows. | Single native binary. |
| **Verdict** | **Selected Core Stack** | Viable alternative, but prone to Windows venv issues | High compilation overhead for iterative development |

---

## 2. Phased Implementation Roadmap

```mermaid
flowchart LR
    P1["Phase 1<br/>Foundation &<br/>Discovery"] --> P2["Phase 2<br/>Config & VMX<br/>(dictTool)"]
    P2 --> P3["Phase 3<br/>Lifecycle &<br/>Snapshots"]
    P3 --> P4["Phase 4<br/>Networking &<br/>Guest Ops"]
    P4 --> P5["Phase 5<br/>MKS GUI &<br/>VMDK Disks"]
    P5 --> P6["Phase 6<br/>Diagnostics &<br/>Workflows"]
    P6 --> P7["Phase 7<br/>Multi-Client QA<br/>& Hardening"]
```

---

### Phase 1: Foundation, Discovery & Process Execution Engine
- **Objectives**:
  - Scaffold TypeScript project with strict compiler settings, ESLint, and `@modelcontextprotocol/sdk`.
  - Implement `DiscoveryEngine`: automated resolution of VMware paths from Windows Registry, version verification (pinning 25H2), service health checks, and Hyper-V/WHP detection.
  - Implement `ExecutionEngine`: asynchronous process launcher, argument array escaping, per-VM concurrency locks, and deterministic timeout cancellation.
  - Implement `AuditLogger`: append-only structured JSONL logging.
- **Verification Gate**:
  - Server starts over `stdio`, registers with test harness, logs discovery findings, and executes a controlled `vmrun` or `vmcli` test call without hanging.

---

### Phase 2: Configuration & VMX Engine (`dictTool`)
- **Objectives**:
  - Build `ConfigEngine` wrapping native `dictTool.exe` for atomic key-value operations (`print`, `add`, `set`, `remove`, `query`).
  - Implement VMX parser fallback with automatic `.vmx.bak` safety backups.
  - Implement `inventory.vmls` reader and synchronizer to ensure changes reflect in the Workstation GUI library.
  - Implement tools: `vm_get_config`, `vm_set_config`, `vm_attach_iso`.
- **Verification Gate**:
  - Modify VMX memory size and display name on an offline test VM using `dictTool`; verify state changes via independent query; confirm no syntax corruption.

---

### Phase 3: VM Lifecycle & Snapshot Management
- **Objectives**:
  - Implement `LifecycleEngine`: orchestrating `vmrun` and `vmcli Power` for headless and GUI power transitions (`start`, `stop`, `reset`, `suspend`, `pause`).
  - Implement 4-stage operation verification: verify power states independently post-execution.
  - Implement `SnapshotEngine`: tree listing (`listSnapshots showTree`), point-in-time creation, rollback, and deletion.
  - Implement tools: `vm_list`, `vm_get_info`, `vm_power_on`, `vm_power_off`, `vm_restart`, `vm_suspend`, `vm_pause`, `snapshot_list`, `snapshot_take`, `snapshot_revert`, `snapshot_delete`.
- **Verification Gate**:
  - Cycle a real VM through on -> pause -> unpause -> snapshot -> off -> revert; verify every state transition via `vmcli Power query`.

---

### Phase 4: Virtual Networking & Guest Operations
- **Objectives**:
  - Build `NetworkEngine`:
    - Implement the **Passive DHCP Lease Sniffer** parsing `C:\ProgramData\VMware\vmnetdhcp.leases` to resolve IP addresses even when VMware Tools is absent.
    - Implement port forwarding configuration via `vmnetnat.conf` / `vmrest`.
  - Build `GuestEngine`:
    - Wrapper for `runProgramInGuest` and `runScriptInGuest` with guest credentials.
    - Bidirectional file transfers (`CopyFileFromHostToGuest`, `CopyFileFromGuestToHost`).
    - Process listing and management in guest.
  - Implement tools: `network_list`, `network_get_leases`, `network_set_port_forward`, `guest_run_command`, `guest_run_script`, `guest_copy_to_guest`, `guest_copy_from_guest`.
- **Verification Gate**:
  - Execute a bash command inside a running Linux guest, transfer a test file, and discover the guest IP passively from host DHCP leases.

---

### Phase 5: MKS Screen Capture, Keystroke Injection & Virtual Disks
- **Objectives**:
  - Build `MKSEngine`:
    - Headless screen capture via `vmcli MKS captureScreenshot <out.png>`.
    - Virtual keyboard HID injection via `vmcli MKS sendKeySequence`.
    - VNC framebuffer configuration fallback in VMX.
  - Build `DiskEngine`:
    - Interface with `vmware-vdiskmanager.exe` (create, expand, convert, defrag, chain check).
    - Media generation: author cloud-init / unattended ISOs using bundled `mkisofs.exe`.
  - Implement tools: `mks_capture_screenshot`, `mks_send_keys`, `vmdk_create`, `vmdk_expand`, `vmdk_repair`.
- **Verification Gate**:
  - Capture an MKS screenshot of a running VM headlessly; verify image resolution and valid PNG headers; inject keystrokes and verify screen change.

---

### Phase 6: Diagnostics, Forensics & High-Level Workflows
- **Objectives**:
  - Build `DiagEngine`:
    - Lockfile (`.lck`) scanner and stale lock purger.
    - Hypervisor log parser for `vmware.log`.
    - Crash dump converter via `vmss2core.exe`.
  - Build `WorkflowEngine`:
    - `workflow_provision_linux`: End-to-end automated provisioning (VMX creation -> VMDK creation -> cloud-init ISO authoring -> attach -> headless boot -> wait for IP -> SSH verification).
    - `workflow_safe_snapshot`: Atomic snapshot with pre-flight disk chain integrity checks.
    - `workflow_clean_teardown`: Graceful shutdown, unregister, and purge.
  - Implement tools: `diag_inspect_locks`, `diag_clean_stale_locks`, `diag_parse_log`, `workflow_provision_linux`, `workflow_safe_snapshot`, `workflow_clean_teardown`.
- **Verification Gate**:
  - Run `workflow_provision_linux` to deploy a functional Linux VM headlessly from an ISO and cloud-init payload without manual intervention.

---

### Phase 7: Multi-Client Testing, MCP Compliance & Hardening
- **Objectives**:
  - Verify seamless operation across diverse MCP clients:
    - Google Antigravity
    - Claude Code & Claude Desktop
    - OpenAI Codex / Custom MCP Client
  - Conduct fuzz testing on input schemas.
  - Perform security boundary audits (path traversal tests, command injection tests).
  - Package distribution as a clean NPM module / standalone binary.
- **Verification Gate**:
  - 100% pass rate on integration test suite across all 22 exposed tools; zero unhandled promise rejections; zero process leaks.

---

## 3. Quality Assurance & Test Strategy

### 3.1 Unit Test Suite (Mocked)
- Unit tests mocking child process spawns to test CLI output parsers (parsing `vmrun list`, `vmcli YAML`, `vmnetdhcp.leases`, and `vmware.log`).
- JSON Schema validation tests ensuring all tool inputs and outputs conform strictly to MCP standards.

### 3.2 Live Integration Test Suite
- Automated end-to-end test suite executing against the local VMware Workstation Pro 25H2 installation.
- Utilizes an isolated temporary VM to test lifecycle, snapshots, VMX modification via `dictTool`, and MKS screenshot capture.

### 3.3 Regression & Stress Testing
- Tests rapid successive tool calls to ensure concurrency locks correctly queue operations without race conditions.
- Simulates aborted operations and verifies timeout recovery and process killing.

---

## 4. Known Limitations & Mitigation Matrix

| # | Known Hypervisor Limitation | Technical Reason | Architectural Mitigation |
| :--- | :--- | :--- | :--- |
| 1 | **`vmrest` lacks Snapshot API** | The REST daemon in Workstation 25H2 does not expose `/snapshots` endpoints. | The server routes snapshot operations to `vmrun` and `vmcli Snapshot` transparently. |
| 2 | **Guest operations require guest auth** | VIX / VMware Tools security model blocks anonymous guest code execution. | Headless operations (MKS capture, key injection, passive DHCP discovery) are provided as zero-auth fallbacks. |
| 3 | **Direct VMX edit while running is unsafe** | VMware Workstation caches VMX in memory and overwrites the file on VM shutdown. | The server strictly blocks file-based VMX modifications when the VM is powered on, unless using hot-add keys. |
| 4 | **`vmrun captureScreen` requires active login** | VIX screen grab hooks into active Windows/X11 user sessions inside the guest. | Use `vmcli MKS captureScreenshot`, which queries the hypervisor framebuffer directly, working even at BIOS/bootloader screens. |
| 5 | **Hyper-V / WHP Coexistence Performance** | Hosted hypervisors running over WHP have higher virtualization overhead than native ring-0 drivers. | The server increases operation timeouts and informs the client LLM via `diag_host_health`. |
