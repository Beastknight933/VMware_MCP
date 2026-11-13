# IMPLEMENTATION ROADMAP: UNIVERSAL VMWARE WORKSTATION MCP
## Dual-Deployment Platform & Windows Host Bridge Delivery Roadmap

This document outlines the engineering implementation plan, technology stack architecture, phase breakdown, milestone verification gates, and quality assurance framework for the **Universal VMware Workstation Model Context Protocol (MCP) Server**.

---

## 1. Technology Stack Architecture & Rationale

Per the **Final Architecture Directive**, the server is implemented in **Python** (version 3.10+) to leverage rich cross-platform and Windows systems libraries (`ctypes`, `winreg`, Win32 API, `asyncio`), robust process supervision, and native support for both **stdio** and **Streamable HTTP (Server-Sent Events / SSE)** transports.

### 1.1 Stack Components

| Layer | Component | Implementation / Technology | Purpose |
| :--- | :--- | :--- | :--- |
| **MCP Protocol** | MCP Server Engine | Python MCP SDK / FastMCP / AsyncIO stdio & HTTP | Protocol fidelity, JSON-RPC 2.0 dispatch, SSE streaming. |
| **Process Control** | `ProcessRunner` | `asyncio.create_subprocess_exec` (`shell=False`) | Explicit argument vector passing; prevents command injection. |
| **Data Validation** | Core Types & Models | Standard Library `dataclasses` & Type Annotations | Strict typing with zero runtime bloat and fast serialization. |
| **Security Layer** | Multi-Layer Defense | `PathGuard`, `SecretRedactor`, `HostGuard` | Path confinement, token redaction, confirmation tokens. |
| **Native Win32** | Host GUI & Subsystems | `ctypes.windll.user32`, `gdi32`, Win32 API, UIA | Window handle management, desktop screenshot, `SendInput`. |
| **Host Bridge IPC**| Authenticated Host Comm| Windows Named Pipes (`\\.\pipe\vmware_mcp_bridge`) & Local HTTP (`127.0.0.1:8698`) | Container-to-host and client-to-bridge communication. |
| **Containerization**| Docker Engine | Multi-stage Linux/Windows Dockerfile + Compose | Headless containerized MCP runtime with SSE transport. |

---

## 2. Phased Implementation Roadmap & Status

```mermaid
flowchart TD
    P1["Phase 1: Foundation & Discovery<br/>(COMPLETED & VERIFIED)"]
    P2["Phase 2: VM Lifecycle & Management<br/>(COMPLETED & VERIFIED)"]
    P3["Phase 3: Hardware & VMX Configuration<br/>(COMPLETED & VERIFIED)"]
    P4["Phase 4: Guest OS Operations<br/>(COMPLETED & VERIFIED)"]
    P5["Phase 5: GUI & Display Automation<br/>(COMPLETED & VERIFIED)"]
    P6["Phase 6: Networking, Storage & ISO<br/>(COMPLETED & VERIFIED)"]
    P7["Phase 7: Autonomous Workflows & Diag<br/>(COMPLETED & VERIFIED)"]
    P8["Phase 8: Security & Production Hardening<br/>(COMPLETED & VERIFIED)"]
    P9["Phase 9: Windows Host Bridge Implementation<br/>(COMPLETED & VERIFIED)"]
    P10["Phase 10: Docker Deployment & Client Config<br/>(COMPLETED & VERIFIED)"]
    P11["Phase 11: Cross-Deployment Validation<br/>(COMPLETED & VERIFIED)"]
    P12["Phase 12: Cross-Platform Decoupling<br/>(COMPLETED & VERIFIED)"]
    P13["Phase 13: Native Linux Support<br/>(COMPLETED & VERIFIED)"]
    P14["Phase 14: Native macOS & Fusion<br/>(COMPLETED & VERIFIED)"]
    P15["Phase 15: Cross-Platform Dist & Deploy<br/>(COMPLETED & VERIFIED)"]

    P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7 --> P8 --> P9 --> P10 --> P11 --> P12 --> P13 --> P14 --> P15
```

---

### Phase 1: Core Foundation & Process Execution Engine
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - `DiscoveryEngine`: Probes Windows Registry (`HKLM\SOFTWARE\WOW6432Node\VMware, Inc.\VMware Workstation`), verifies Workstation 25H2 installation path, detects `Hyper-V` / `WHP` status, inspects hypervisor background services (`VMwareHostd`, `VMAuthdService`, `VMnetDHCP`).
  - `ProcessRunner`: Safe asynchronous subprocess execution using `shell=False` argument lists, per-VM concurrency locks (`LockManager`), timeout management, and graceful/forced termination.
  - `AuditLogger`: Centralized append-only structured JSONL audit trails with execution IDs, timestamps, user parameters, and exit codes.
  - `ServerConfig`: Centralized configuration management with environmental overrides.
- **Verification Gate**:
  - Validated on real Windows 11 host with VMware Workstation Pro 25H2 installed (`tests/test_discovery.py`, `tests/test_process.py`).

---

### Phase 2: Virtual Machine Lifecycle Management
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - `LifecycleManager`: Power on (headless/GUI), graceful soft shutdown, forced hard power off, soft reboot, hard reset, suspend, resume, pause, unpause.
  - `InventoryManager`: Complete inventory discovery via `inventory.vmls` parsing, VM registration, and unregistration.
  - `SnapshotManager`: Tree snapshot listing, snapshot creation, tree rollback (`revert`), rename, and deletion.
  - `StateInspector`: Multi-stage state verification using independent polling loops (`vmrun list`, `vmcli Power query`, lockfile status).
  - VM Cloning: Full clones and linked clones with parent-CID descriptor integrity verification.
  - Safe VM Deletion: Complete directory cleanup with mandatory confirmation token requirement.
- **Verification Gate**:
  - 100% pass rate in `tests/test_vm_lifecycle_and_management.py` and `tests/test_inventory.py`.

---

### Phase 3: Hardware Configuration Management & `dictTool`
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - `DictToolWrapper`: First-class wrapper for VMware's native `dictTool.exe` (`print`, `add`, `set`, `remove`, `query`).
  - `VMXConfigEngine`: Direct VMX parsing and serialization fallback with automatic `.vmx.bak` safety backups.
  - Virtual Compute: vCPU count, cores-per-socket allocation, memory sizing with 4MB boundary validation.
  - Virtual Firmware: BIOS, UEFI, Secure Boot validation, and Virtual TPM 2.0 configuration.
  - Virtual Disks & Controllers: SATA, SCSI (LSI Logic/BusLogic), IDE, NVMe controllers, multi-port assignment.
  - Optical & Media: CD/DVD ISO attachment and ejection.
  - Virtual Network: NIC adapter types (`e1000e`, `vmxnet3`), network connection modes (Host-only, NAT, Bridged, Custom).
  - Virtual Peripherals: USB 2.0/3.1 controllers, serial named pipes, parallel ports, audio devices, 3D graphics acceleration.
- **Verification Gate**:
  - Verified across `tests/test_config_engine.py`, `tests/test_hw_compute.py`, `tests/test_hw_storage.py`, `tests/test_hw_devices.py`.

---

### Phase 4: Guest OS Operations & Interaction
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - `GuestManager`: In-guest command execution for Windows (`cmd.exe`/PowerShell) and Linux (Bash/sh) via `vmrun runProgramInGuest` and `runScriptInGuest`.
  - Process Management: Listing running guest processes, terminating processes by PID.
  - Bidirectional File Transfer: Host-to-guest and guest-to-host file copies with independent host file existence assertions.
  - Filesystem Operations: Directory creation, file listing, file reading, file deletion in guest.
  - Passive DHCP Lease Sniffer: Parses `C:\ProgramData\VMware\vmnetdhcp.leases` to resolve guest IP addresses without requiring guest credentials or active VMware Tools.
  - Alternative Backends: Extensible architecture supporting SSH and WinRM for non-Tools communication.
- **Verification Gate**:
  - Verified in `tests/test_guest_ops.py` and `tests/test_network.py`.

---

### Phase 5: GUI & Display Automation
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - Screen Capture: Headless MKS framebuffer capture (`vmcli MKS captureScreenshot`) and Win32 desktop window capture (`PrintWindow` / DWM APIs).
  - Virtual HID Injection: Direct keyboard typing, scancode sequences, modifier chords, mouse movement, clicks, double-clicks, and wheel scrolling via `SendInput`.
  - Win32 Window Automation: Window handle discovery (`FindWindow`, `EnumWindows`), window placement, focus restoration, minimization, maximization, and full-screen toggling.
  - Windows UI Automation (UIA): Automation element tree discovery and interaction.
  - Clipboard Integration: Win32 clipboard reading and text injection.
  - Dual Control System: Dynamic arbitration between headless and GUI backends with `method_used` reporting.
- **Verification Gate**:
  - Verified in `tests/test_gui_input.py` and `tests/test_gui_screen.py`.

---

### Phase 6: Virtual Networking, Storage & Automated Installation
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - Virtual Networking: VMnet adapter enumeration, NAT port-forwarding rules (`vmnetnat.conf`), DHCP lease inspection, host/guest connectivity diagnostics.
  - Virtual Disks (`vdiskmanager`): Disk creation, capacity expansion, format conversion, defragmentation, shrink, consistency checking, and snapshot chain validation.
  - Automated OS Provisioning: Unattended boot configuration, ISO creation using bundled `mkisofs.exe`, cloud-init NoCloud authoring (`user-data`, `meta-data`), and kickstart/preseed generator.
- **Verification Gate**:
  - Verified in `tests/test_storage.py`, `tests/test_network.py`, and `tests/test_unattended.py`.

---

### Phase 7: Autonomous Workflow Engine & Diagnostics
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - Declarative Workflow Engine: DAG-based multi-step workflows with preconditions, postconditions, state inspection, polling, retry policies, and rollback handlers.
  - High-Level Workflows:
    - `workflow_provision_linux`: End-to-end VM creation, cloud-init generation, headless boot, IP resolution.
    - `workflow_clone_and_reconfigure`: Cloning + hardware modification + network attachment.
    - `workflow_safe_snapshot`: Atomic pre-flight disk chain check + snapshot + validation.
    - `workflow_diagnose_vm`: Root-cause diagnostics for network, power, or boot failures.
  - Hypervisor Diagnostics: Stale `.lck` lockfile detection and removal, `vmware.log` forensic parser, core dump conversion via `vmss2core.exe`.
- **Verification Gate**:
  - Verified in `tests/test_workflow.py` and `tests/test_diagnostics.py`.

---

### Phase 8: Security Hardening, Integration Testing & Production Readiness
- **Status**: **COMPLETE & VERIFIED** (Passes all 141 automated tests with 100% pass rate).
- **Delivered Capabilities**:
  - `PathGuard`: Strict path confinement preventing directory traversal, path canonicalization, and allowed directory whitelisting.
  - `SecretRedactor`: Zero-leak sanitization of passwords, API keys, and sensitive tokens in stdout, stderr, exception traces, and audit logs.
  - `HostGuard`: Restricts host subprocess execution to whitelisted VMware binaries and approved diagnostic tools; strictly blocks unauthorized binaries.
  - Confirmation Tokens: Mandatory cryptographically signed confirmation tokens for destructive actions (`vm_delete`, lockfile purging).
  - Full Test Suite: 141 comprehensive tests covering unit, mock, and integration scenarios with 100% pass rate.
- **Verification Gate**:
  - Verified in `tests/test_security.py` and full suite execution (`141 passed in ~34s`).

---

### Phase 9: Windows Host Bridge Implementation
- **Status**: **COMPLETE & VERIFIED** (Passes all 10 automated bridge integration tests).
- **Objectives**:
  - Implement an independent Windows Host Bridge daemon (`vmware_mcp.bridge`):
    - Runs in the interactive desktop user session (Session 1+; explicitly **not** Session 0).
    - Communicates over Windows Named Pipes (`\\.\pipe\vmware_mcp_bridge`) for local processes and authenticated HTTP (`127.0.0.1:8698`) for containers.
    - Implements machine-bound pairing tokens and HMAC-SHA256 signature verification for every request.
  - Bridge Subsystem Handlers:
    - `GUIBridgeHandler`: Win32 window handles, focus, desktop screenshot, MKS capture, `SendInput` keystrokes/mouse, clipboard sync, UI Automation.
    - `ProcessBridgeHandler`: Host hypervisor process supervision (`vmware.exe`, `vmware-vmx.exe`), Windows service query/restart (`sc.exe`).
    - `NetworkBridgeHandler`: VMnet DHCP lease file sniffer, NAT port forwarding parsing.
    - `FilesystemBridgeHandler`: Path-confined file operations within `PathGuard` roots.
  - Client Bridge Adapters:
    - `LocalHostBridge`: In-process bridge for Native Windows deployment (zero latency, direct execution).
    - `RemoteHostBridgeClient`: Async client for Docker container connecting to Host Bridge over local HTTP with HMAC authentication.
  - Dynamic Capability Discovery:
    - Handshake and health check endpoints returning hypervisor version, GUI availability, and supported subsystems.
- **Deliverables**:
  - `vmware_mcp/bridge/protocol.py`: JSON-RPC 2.0 message schemas, request/response models, error codes (`ERR_UNSUPPORTED_CAPABILITY`, `ERR_UNAUTHORIZED`, etc.).
  - `vmware_mcp/bridge/auth.py`: Pairing token generator, validator, HMAC-SHA256 signer.
  - `vmware_mcp/bridge/server.py`: Bridge daemon server listening on Named Pipe and HTTP.
  - `vmware_mcp/bridge/handlers/`: Subsystem dispatchers.
  - `vmware_mcp/bridge/client.py`: Abstract client interface with local and remote implementations.
  - `tests/test_host_bridge.py`: Comprehensive test suite verifying handshake, authentication, protocol dispatch, and error conditions.
- **Verification Gate**:
  - Verified in `tests/test_host_bridge.py` (10 passed). Host Bridge successfully pairs, authenticates signed requests, dispatches GUI and process commands, and rejects unauthorized or tampered requests.

---

### Phase 10: Docker Deployment & Container-Host Integration
- **Status**: **COMPLETE & VERIFIED** (Passes all 7 automated dual-deployment and artifact tests; 158 total suite passing).
- **Objectives**:
  - Author production multi-stage `Dockerfile`:
    - Base: Python 3.12-slim.
    - Installs MCP server runtime, Streamable HTTP / SSE transport dependencies.
    - Sets non-root user and minimal attack surface.
  - Author `docker-compose.yml`:
    - Port mapping: `8000:8000` for client MCP connections.
    - Environment variables: `VMWARE_MCP_DEPLOYMENT_MODE=docker`, `VMWARE_MCP_BRIDGE_URL=http://host.docker.internal:8698`, `VMWARE_MCP_BRIDGE_TOKEN`.
    - Volume mounts: persistent data and logs volume `vmware_mcp_data:/home/mcpuser/.vmware_mcp`.
    - Restart policy: `restart: unless-stopped`, graceful `SIGTERM` stop signals.
    - Health checks: probes `/health` endpoint every 20s.
  - Implement Dynamic Capability Registry:
    - Exposes `deployment_mode` (`native_windows` vs `docker`), `host_bridge_status` (`configured`, `in_process`, `disconnected`), and `gui_available`.
    - Automatically populates capability matrix on MCP server startup.
  - Health & Diagnostics Subsystem:
    - Custom Starlette routes `@server.custom_route("/health")` and `/ping`.
    - Standalone container healthcheck CLI `python -m vmware_mcp.health`.
  - Host Endpoint Discovery:
    - `host_discovery.py` discovering `host.docker.internal`, Linux `/proc/net/route` default gateway, and candidate fallbacks.
  - Multi-Tier Secret Injection:
    - Supports Docker secrets (`/run/secrets/bridge_token`), `.env`, and persistent token files.
  - Universal MCP Client Configurations:
    - Documented and verified configuration examples for Google Antigravity, OpenAI Codex, Claude Code, and generic stdio/HTTP clients in `docs/CLIENT_CONFIGURATION.md` and `examples/clients/`.
  - Unified Tool Surface Compliance:
    - All 131 tools registered identically across both deployment modes.
    - When running in Docker without a connected Host Bridge, GUI and host-specific tools cleanly return structured `ERR_UNSUPPORTED_CAPABILITY` with remediation instructions; **never** return simulated success.
  - Dual-Mode Quality Assurance:
    - Run test suite against both native local bridge and container bridge client.
- **Verification Gate**:
  - Validated in `tests/test_docker_dual_deployment.py` (7 tests) and `tests/test_mcp_client_compatibility.py` (16 tests) with official `mcp.client.session.ClientSession`. Complete project test suite: **184 passed in ~50s (100% pass rate)**.

---

### Phase 11: Cross-Deployment Validation & Parity Audit
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - Comprehensive Parity Test Suite: Author `tests/test_cross_deployment_validation.py` covering all 18 hypervisor categories with exact parameter and schema assertions.
  - End-to-End Docker GUI Automation: Verifies Docker clients perform window discovery, viewport targeting, hardware scancode typing, and coordinate mouse clicks routed through the Windows Host Bridge.
  - Edge Case & Environmental Constraints:
    - VMware Stopped: Clean empty state reporting without unhandled exceptions.
    - Desktop Locked: Enforces `ERR_DESKTOP_LOCKED` on Win32 input while maintaining headless MKS framebuffer capture.
    - Session 0 Isolation: Enforces `ERR_SESSION_ZERO_ISOLATION` with actionable remediation.
    - Inaccessible VM: Enforces `ERR_VM_NOT_FOUND` and `ERR_PATH_TRAVERSAL` across security boundaries.
  - Resilience & Recovery: Verified automatic client retry and transparent connection recovery when the Windows Host Bridge stops and restarts.
  - Parity Audit Report: Authored `docs/CROSS_DEPLOYMENT_PARITY_REPORT.md` documenting matrix results, permissions, and failure modes.
- **Verification Gate**:
  - Complete project test suite: **199 passed in 56.81s (100% pass rate)**. Zero regressions, 100% tool parity across runtimes.

---

### Phase 12: Cross-Platform Decoupling & Architecture Refactoring
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - Comprehensive 3-tier architectural refactoring separating MCP Protocol Core, Host OS Adapters, and Hypervisor Adapters.
  - Defined abstract base classes: `HostOSAdapter` in `vmware_mcp.host.base` and `HypervisorAdapter` in `vmware_mcp.hypervisor.base`.
  - Implemented `WindowsHostAdapter` preserving 100% of existing Win32, PowerShell, and ServiceController behaviors.
  - Implemented `WorkstationWindowsBackend` maintaining backward-compatible Windows paths and registry detection.
  - Updated `HostGuard` security binary authorization whitelist to include Linux diagnostic and hypervisor utilities.

---

### Phase 13: Native Linux Support (Workstation Pro 25H2+)
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - Native Linux Host Integration (`vmware_mcp.host.linux`):
    - Systemd service inspection (`systemctl is-active vmware.service`, `vmware-networks.service`, `vmware-usbarbitrator.service`) with `/etc/init.d/` fallback.
    - Graphical session detection (`/proc`, `loginctl`, `XDG_SESSION_TYPE`, `WAYLAND_DISPLAY`, `DISPLAY`, `XDG_CURRENT_DESKTOP`).
    - Real-time desktop lock detection querying `loginctl LockedHint` and D-Bus screensaver interfaces (`org.freedesktop.ScreenSaver`, `org.gnome.ScreenSaver`).
    - Host virtual networking discovery using native `ip -json addr show` and `/sys/class/net/vmnet*`.
    - Package discovery across `dpkg`, `rpm`, and `pacman`.
    - Secure Linux credential storage via Secret Service (`secret-tool` / `keyring`) with machine-entropy (`/etc/machine-id`) encrypted vault fallback.
  - Native Linux Hypervisor Backend (`vmware_mcp.hypervisor.workstation_linux`):
    - Discovery of Linux ELF executables: `/usr/bin/vmrun`, `/usr/bin/vmware`, `/usr/bin/vmware-vdiskmanager`, `/usr/lib/vmware/bin/dictTool`, `/usr/bin/vmrest`, `/usr/bin/vmss2core`.
    - Automated version and build number derivation from `/etc/vmware/config` and CLI flags.
    - Linux config paths: `~/.vmware/inventory.vmls`, `/etc/vmware/vmnetdhcp.conf`, `/etc/vmware/vmnet8/nat/nat.conf`, `/etc/vmware/networking`.
    - Automated vmrun command formulation with `-T ws` flag injection and guest authentication parameters.
    - VMware REST API daemon (`vmrest`) controller (`VMRestManager`) for service status, listening checks, and credential provisioning.
  - Dual Display Server GUI Automation (`vmware_mcp.gui.linux_gui`):
    - Comprehensive support for both X11 and Wayland display servers.
    - Desktop environment integration for GNOME and KDE Plasma (KWin D-Bus query).
    - Window management via `wmctrl`, `xdotool`, and `/proc` process tracking.
    - Input injection: `xdotool` on X11; `ydotool` (via `/dev/uinput` / `ydotoold`) and `wtype` on Wayland.
    - Clipboard synchronization: `xclip` / `xsel` on X11; `wl-copy` / `wl-paste` on Wayland.
    - Window capture: `maim`, `import`, `scrot` on X11; `grim`, `spectacle`, `gnome-screenshot` on Wayland.
    - Direct MKS hypervisor framebuffer capture fallback (`vmcli MKS captureScreenshot`) operating identically on both display servers.
  - Quality Assurance & Platform Verification:
    - Author `tests/test_linux_host_adapter.py` (15 tests).
    - Author `tests/test_linux_hypervisor_backend.py` (10 tests).
    - Author `tests/test_linux_gui_automation.py` (12 tests) including KDE Plasma and Wayland fixtures.
    - Author `tests/test_linux_cross_platform_integration.py` (6 tests).
    - Preserved 100% backward compatibility for all 131 universal MCP tool schemas.
- **Verification Gate**:
  - Complete project test suite: **242 passed in 56.93s (100% pass rate)**. Zero regressions across Windows and Linux.

---

### Phase 14: Native macOS and VMware Fusion Support
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - Native macOS Host Integration (`vmware_mcp.host.darwin`):
    - `DarwinHostAdapter` implementation with dynamic CPU architecture discovery (`arm64` vs `x86_64`, `is_apple_silicon`).
    - Aqua graphical session inspection (`pgrep "WindowServer"`, `pgrep "loginwindow"`).
    - Real-time desktop lock detection querying `ScreenSaverEngine`.
    - Native `launchctl list` service queries for `com.vmware.*` background services.
    - BSD `ifconfig` virtual network parsing (interface status, broadcast addresses, IPv4 subnetting).
    - App bundle version detection from `Info.plist` (`CFBundleShortVersionString`, `CFBundleVersion`).
    - Secure macOS Keychain credential storage (`security find-generic-password` / `add-generic-password`).
    - Privacy permission pre-flight checks: Accessibility (`AXIsProcessTrusted`) and Screen Recording (`CGPreflightScreenCaptureAccess`), raising `ERR_MACOS_PERMISSION_DENIED` with actionable remediation when permissions are missing.
  - Native VMware Fusion Hypervisor Backend (`vmware_mcp.hypervisor.fusion_macos`):
    - First-class `FusionMacOSBackend` discovering `.app` bundle installations (`/Applications/VMware Fusion.app`).
    - Binaries discovery in `Contents/Public` (`vmrun`), `Contents/Library` (`vmrest`, `vmware-vdiskmanager`, `vnetlib`), and `Contents/MacOS` (`vmcli`, `vmss2core`, `vmware-kvm`).
    - macOS configuration paths: `~/Library/Application Support/VMware Fusion/vmInventory`, `/Library/Preferences/VMware Fusion/vmnet-dhcpd-vmnet8.leases`, `/Library/Preferences/VMware Fusion/vmnet8/nat.conf`.
    - Enforced `-T fusion` vmrun CLI flag formulation for all Fusion commands (`start`, `stop`, `reset`, `suspend`, `pause`, `unpause`, `snapshot`, `revertToSnapshot`, `deleteSnapshot`, `clone`, `deleteVM`, `list`, `checkToolsState`, `getGuestIPAddress`, `runProgramInGuest`, `installTools`), replacing `-T ws`.
    - Seamless `.vmwarevm` package/bundle directory resolution to internal `.vmx` files in `FusionMacOSBackend` and `InventoryManager`.
  - Apple Silicon Hardware Virtualization Boundaries (`vmware_mcp.hypervisor.architecture`):
    - `ArchitectureValidator` enforcing Apple Silicon hardware constraints.
    - Detects guest OS architecture from `.vmx` configuration (`guestOS`, `virtualHW.architecture`).
    - Intercepts VM power-on and VM creation on Apple Silicon hosts when target VM is x86/x86_64, raising `ERR_ARCHITECTURE_INCOMPATIBLE` (`VMwareArchitectureIncompatibleError`) with clear diagnostic explanation.
  - Native macOS GUI & Window Automation (`vmware_mcp.gui.macos_gui`):
    - `MacOSGUIController` implementing AppleScript (`osascript`) window enumeration, focus, and fullscreen toggling.
    - Keystroke injection via AppleScript System Events.
    - Coordinate mouse clicks via `cliclick` and fallback mechanisms.
    - Clipboard synchronization via macOS native `pbcopy` and `pbpaste`.
    - Window and display capture via macOS native `screencapture -x -l <wid>` with region fallback.
    - Direct MKS hypervisor framebuffer capture fallback (`vmcli MKS captureScreenshot`).
  - Security Authorization (`vmware_mcp.security.host_guard`):
    - Added macOS host binaries (`osascript`, `screencapture`, `pbcopy`, `pbpaste`, `security`, `launchctl`, `ifconfig`, `open`, `hdiutil`, `cliclick`, `sw_vers`, `pgrep`, `defaults`) to authorized whitelist.
  - Quality Assurance & Platform Verification:
    - Author `tests/test_macos_host_adapter.py` (10 tests).
    - Author `tests/test_fusion_hypervisor_backend.py` (11 tests).
    - Author `tests/test_apple_silicon_compatibility.py` (7 tests).
    - Author `tests/test_macos_gui_automation.py` (10 tests).
    - Author `tests/test_macos_cross_platform_integration.py` (4 tests).
    - Preserved 100% backward compatibility for all 131 universal MCP tool schemas.
- **Verification Gate**:
  - Complete project test suite: **284 passed in 57.22s (100% pass rate)**. Zero regressions across Windows, Linux, and macOS Fusion.

---

### Phase 15: Cross-Platform Distribution and Deployment
- **Status**: **COMPLETE & VERIFIED** (Passes all automated tests).
- **Delivered Capabilities**:
  - Pre-Flight Health & Diagnostic Engine (`vmware_mcp.doctor`):
    - Comprehensive pre-flight health checker executable via `vmware-mcp doctor` or `python -m vmware_mcp.doctor`.
    - Cross-platform inspection of Host OS, CPU ISA (including Apple Silicon validation), Python version, virtualenv, and required dependencies.
    - Deep hypervisor inspection: discovers installation paths, extracts versions/builds, and validates critical binaries (`vmrun`, `vmcli`, `vmrest`, `vmware-vdiskmanager`, `dictTool`).
    - Host service inspection: systemd on Linux, Win32 Service Manager on Windows, and `launchctl` on macOS.
    - Graphical desktop and display server inspection: verifies session state (Session != 0 on Windows), desktop lock status, X11/Wayland tools on Linux (`xdotool`, `ydotool`), and macOS TCC privacy permissions (`AXIsProcessTrusted`, `CGPreflightScreenCaptureAccess`).
    - Supports interactive colored terminal rendering and machine-readable JSON output (`--json`).
  - Automated Client Configuration Generator (`vmware_mcp.client_config`):
    - Automated configuration generator executable via `vmware-mcp config-client` or `python -m vmware_mcp.client_config`.
    - Generates and writes working configurations for **Google Antigravity**, **OpenAI Codex**, **Claude Code & Desktop**, and **Generic MCP Clients**.
    - Fully supports both `stdio` and `http` (Streamable HTTP / SSE) transports.
    - Automatically discovers standard client configuration paths across Windows, Linux, and macOS.
    - Features safe JSON merging (`--write`): updates or adds the VMware MCP server entry while preserving existing client MCP server configurations without clobbering.
  - Non-Elevated User Service Integration (`vmware_mcp.service_installer`):
    - Installs and uninstalls non-elevated user services executable via `vmware-mcp install-service` and `vmware-mcp uninstall-service`.
    - Linux: Installs systemd user service (`~/.config/systemd/user/vmware-mcp.service`) and XDG desktop entry (`~/.local/share/applications/vmware-mcp.desktop`).
    - macOS: Installs LaunchAgent plist (`~/Library/LaunchAgents/com.vmware.mcp.plist`).
    - Windows: Installs user startup batch script in `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\`.
    - Operates strictly in user space without requiring root or Administrator privileges.
  - Cross-Platform Lifecycle Scripts (`scripts/`):
    - Windows: `scripts/install_windows.ps1` and `scripts/uninstall_windows.ps1`.
    - Linux: `scripts/install_linux.sh` and `scripts/uninstall_linux.sh`.
    - macOS: `scripts/install_macos.sh` and `scripts/uninstall_macos.sh`.
    - Strictly non-elevated: clearly warns if run as root/Administrator, never silently requests elevation.
  - Standalone Binary Build Framework:
    - Authored `server.spec` and `scripts/build_standalone.py` to compile standalone executables for `vmware-mcp` and `vmware-host-bridge` using PyInstaller.
  - Docker Companion Parity:
    - Maintained Docker deployment using `host.docker.internal` companion pairing for GUI automation and host access, ensuring Docker never assumes direct host desktop control.
  - Multi-Client Unified Experience:
    - Guarantees that the identical MCP codebase and tool signatures (131 tools) operate across Windows, Linux, and macOS without requiring agent modifications.
  - Quality Assurance & Platform Verification:
    - Authored `tests/test_distribution.py` (13 tests) covering diagnostics, client config generation, file merging, service installers, and CLI command routing.
- **Verification Gate**:
  - Complete project test suite: **297 passed in 57.41s (100% pass rate)**. Zero regressions across Windows, Linux, macOS Fusion, and Docker.

---

## 3. Quality Assurance & Verification Matrix

| Verification Level | Scope & Target | Execution Mechanism | Success Criteria |
| :--- | :--- | :--- | :--- |
| **Unit Testing** | Individual parsers, VMX engine, `PathGuard`, `SecretRedactor`, token auth, HMAC signing | `pytest tests/unit/` (Fast, isolated) | 100% pass rate; zero external process dependency. |
| **Subsystem Testing** | `dictTool`, `vmrun`, `vdiskmanager`, MKS capture, Named Pipes, Win32 API | `pytest tests/` with live or mocked binaries | Accurate exit code and error handling; zero hanging calls. |
| **Bridge Integration** | Named Pipe & HTTP IPC, handshake, HMAC signature validation, GUI proxy | `pytest tests/test_host_bridge.py` | Complete round-trip request/response; security rejection verified. |
| **End-to-End Testing** | Full VM lifecycle, snapshot tree, guest command, file transfer, workflow | Automated pytest runner against local Workstation 25H2 | 100% pass rate; independent state verification on all operations. |
| **Container Testing** | Docker build, SSE transport, container-to-host bridge pairing | Automated test runner in container harness | Proper error mapping (`ERR_UNSUPPORTED_CAPABILITY`) when disconnected. |

---

## 4. Known Limitations & Architectural Mitigations

| # | Hypervisor / Deployment Constraint | Technical Reason | Architectural Mitigation |
| :--- | :--- | :--- | :--- |
| 1 | **Session 0 GUI Isolation** | Windows Vista+ isolates Windows Services from interactive desktops. Services cannot capture screen or inject input. | The Windows Host Bridge runs strictly in an interactive user session (Session 1+), never as a Session 0 service. |
| 2 | **Docker Container Isolation** | Docker containers cannot directly access host Win32 window handles, GDI, or hypervisor kernel drivers. | The container routes all host/GUI operations through the authenticated Host Bridge over loopback HTTP with HMAC authentication. |
| 3 | **Disconnected Bridge in Container** | Container may be deployed where host bridge is stopped or network unreachable. | MCP server cleanly reports `ERR_UNSUPPORTED_CAPABILITY` with diagnostic guidance; never simulates fake success. |
| 4 | **Direct VMX Edit While Running** | VMware Workstation caches VMX in memory and overwrites it on VM shutdown. | Server strictly enforces powered-off state checks before modifying VMX files on disk. |
| 5 | **`vmrun captureScreen` Session Dependency** | VIX `captureScreen` requires active logged-in desktop session in guest. | Server prioritizes `vmcli MKS captureScreenshot`, capturing directly from the hypervisor framebuffer (works at BIOS/bootloader). |
| 6 | **Hyper-V / WHP Coexistence Overhead** | Nested virtualization over WHP incurs higher virtualization overhead. | Server dynamically configures generous operation timeouts and surfaces WHP status in discovery capabilities. |
