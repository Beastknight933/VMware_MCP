# SYSTEM ARCHITECTURE: UNIVERSAL VMWARE WORKSTATION MCP
## Production Dual-Deployment Platform & Windows Host Bridge Specification

This document defines the finalized, production-grade system architecture for the **Universal VMware Workstation Model Context Protocol (MCP) Server**. It specifies the dual deployment architecture (Native Windows and Docker-based), the independent Windows Host Bridge, the Dual Control system (Headless and GUI), the unified tool interface, the dynamic capability registry, and the multi-layered security model.

---

## 1. High-Level Architectural Blueprint

The platform is designed around strict separation of concerns, ensuring that client LLM agents (Google Antigravity, OpenAI Codex, Claude Code, or any standard MCP client) interact with a consistent, context-optimized tool surface, while the underlying execution layers dynamically orchestrate between Headless and GUI backends across Native Windows and Docker environments.

```mermaid
flowchart TD
    subgraph Client_Layer ["MCP Client Layer (Agnostic)"]
        Client["AI Agent / MCP Client<br/>(Google Antigravity, OpenAI Codex, Claude Code, etc.)"]
    end

    subgraph Deployment_Choices ["Dual Deployment Architectures"]
        subgraph Native_Deployment ["Mode A: Native Windows Deployment (Primary & Reference)"]
            MCP_Native["Universal VMware MCP Server<br/>(Local Python Runtime)"]
            Transport_Local["Transport: stdio / Streamable HTTP (Port 8000)"]
            Native_Bridge["Local / In-Process Host Bridge<br/>(Direct Win32, CLI & Filesystem)"]
        end

        subgraph Docker_Deployment ["Mode B: Docker Deployment (Containerized)"]
            MCP_Container["Universal VMware MCP Container<br/>(Isolated Linux/Windows Container)"]
            Transport_HTTP["Transport: Streamable HTTP / SSE (Port 8000)"]
            Host_Comm["Authenticated Host Comm Layer<br/>(Pairing Token / HMAC Authenticated IPC)"]
        end
    end

    subgraph Host_Bridge_Layer ["Interactive Windows Host Bridge (User Session)"]
        Host_Bridge["Windows Host Bridge Daemon<br/>(Runs in Interactive Desktop User Session - NOT Session 0)"]
        
        subgraph Bridge_Subsystems ["Host Bridge Capabilities"]
            Win32_GUI["Win32 Window Management<br/>(Handles, DWM, Placement)"]
            Screen_Capture["Screen Capture Engine<br/>(MKS Framebuffer, Window Grab)"]
            HID_Input["HID Virtual Input Injection<br/>(SendInput, Scancodes, Mouse)"]
            Clip_UIA["Clipboard & UI Automation<br/>(Sync, Accessibility Tree)"]
            Host_Process["Host Process & Services<br/>(vmware.exe, VMnetDHCP, NAT)"]
            Host_FS["Host Boundary Filesystem<br/>(PathGuard Confinement, VMX, VMDK)"]
        end
    end

    subgraph VMware_Target ["VMware Hypervisor & Virtual Machines"]
        Hypervisor_Binaries["VMware 25H2 Binaries<br/>(vmcli, vmrun, dictTool, vdiskmanager)"]
        VMware_GUI["VMware Workstation GUI<br/>(vmware.exe Desktop Windows)"]
        Guest_VM["Target Virtual Machines<br/>(Linux / Windows Guests + VMware Tools)"]
    end

    %% Client Connections
    Client <-->|stdio or HTTP/SSE| MCP_Native
    Client <-->|Streamable HTTP / SSE| MCP_Container

    %% Native Flow
    MCP_Native --> Native_Bridge
    Native_Bridge --> Hypervisor_Binaries
    Native_Bridge --> VMware_GUI
    Native_Bridge --> Guest_VM

    %% Docker Flow
    MCP_Container --> Host_Comm
    Host_Comm <-->|Authenticated Local IPC<br/>Named Pipe / Secure Local Socket| Host_Bridge
    Host_Bridge --> Bridge_Subsystems
    Bridge_Subsystems --> Hypervisor_Binaries
    Bridge_Subsystems --> VMware_GUI
    Bridge_Subsystems --> Guest_VM
```

---

## 2. Dual Deployment Architecture

The platform officially supports two deployment topologies sharing an identical tool contract:

### 2.1 Mode A: Native Windows Deployment (Primary & Reference Implementation)
- **Runtime Environment**: Standard Windows user session on Windows 10/11 x64.
- **Client Transports**:
  - `stdio`: Zero-latency pipe communication directly managed by local AI clients (Antigravity, Claude Code CLI, OpenAI Codex CLI).
  - `Streamable HTTP / SSE`: Local daemon listening on `127.0.0.1:8000`.
- **Execution Path**: The MCP server loads `vmware_mcp.core` and uses in-process host adapters (`LocalHostBridge`) for direct hypervisor CLI dispatch, Win32 API calls, and local filesystem I/O.
- **Prerequisites**: Python 3.10+ and VMware Workstation Pro 25H2 installed natively on the Windows host. Docker is **not** required.

### 2.2 Mode B: Docker-Based Deployment (Containerized)
- **Runtime Environment**: Containerized execution engine running inside an isolated Docker container.
- **Client Transport**: Streamable HTTP / Server-Sent Events (SSE) bound to host/container port `8000`.
- **Host Communication**: The container **never** assumes direct access to the host desktop or hypervisor kernel. Instead, all host-bound operations route through the **Authenticated Host Communication Layer** to the Windows Host Bridge.
- **Pairing & Authentication**: The container pairs with the Host Bridge using machine-bound pairing tokens and HMAC-signed request envelopes.
- **Volume Mounts**: Target VM directories can be mounted into the container as read/write volumes, or manipulated via the Host Bridge file proxy.

---

## 3. Windows Host Bridge Architecture

### 3.1 Purpose & Execution Context
Capabilities such as window handle inspection, direct frame buffer capture, interactive mouse/keyboard injection, Windows UI Automation (UIA), clipboard synchronization, and host networking configuration cannot run reliably inside an isolated container, nor can they run inside a Windows Service running in **Session 0** (which lacks an interactive desktop window station).

The **Windows Host Bridge** (`vmware_host_bridge`):
- Runs strictly as an interactive Windows user-session process (Session 1+).
- Operates with standard user or administrator rights within the user's desktop context.
- Acts as the authoritative gateway for all host-specific operations requested by containerized or native MCP runtimes.

### 3.2 Authenticated Local IPC Protocol (BridgeProtocol v1.0)
The Host Bridge exposes a versioned, secure IPC interface:
- **Local Native Transport**: Windows Named Pipe (`\\.\pipe\vmware_mcp_bridge`) with Windows Security Descriptors restricting access to the local user account.
- **Container / Remote Transport**: Loopback TCP/HTTP/WebSocket socket bound exclusively to `127.0.0.1:8698` with mandatory Bearer Token or HMAC header authentication.
- **Protocol Format**: Standardized JSON-RPC 2.0 protocol (`BridgeProtocol v1.0`).

#### Message Envelope Specification:
```json
{
  "jsonrpc": "2.0",
  "id": "req_84f92c10",
  "method": "bridge.gui.capture_screenshot",
  "params": {
    "vmx_path": "C:\\Virtual Machines\\Ubuntu\\Ubuntu.vmx",
    "backend": "mks",
    "include_base64": true
  },
  "auth": {
    "token": "hmac_sha256_signature_or_shared_secret",
    "timestamp": 1731535200
  },
  "timeout_sec": 30.0
}
```

### 3.3 Host Bridge Capabilities & Services
The Host Bridge exposes 10 distinct service domains:
1. **Window Management**: Enumerates top-level Win32 windows (`FindWindowEx`, `GetWindowText`), locates `vmware.exe` tabs, queries window rectangles, and manages window states (minimize, restore, bring to foreground).
2. **Screen Capture**: Dispatches headless MKS framebuffer capture (`vmcli MKS captureScreenshot`) or interactive window grabs (`PrintWindow` / DWM API).
3. **HID Input Injection**: Injects scancodes and virtual keystrokes directly via `SendInput` or hypervisor scancode streams; moves, clicks, and scrolls the virtual or desktop cursor.
4. **Clipboard Synchronization**: Reads and writes text and bitmap data from the Windows clipboard.
5. **Windows UI Automation (UIA)**: Traverses the accessibility tree of the VMware Workstation application to locate modal dialogs, license prompts, and installer buttons.
6. **Host Process Inspection**: Queries running hypervisor processes (`vmware.exe`, `vmware-vmx.exe`, `vmcli.exe`, `vmrun.exe`) and inspects PID lock holders.
7. **Windows Host Services**: Manages and queries VMware host daemons (`VMAuthdService`, `VMnetDHCP`, `VMware NAT Service`, `VMUSBArbService`) via the Windows Service Control Manager.
8. **Host Networking Interfaces**: Discovers VMnet adapters, parses active DHCP lease records (`vmnetdhcp.leases`), and queries NAT rules (`vmnetnat.conf`).
9. **Host Boundary Filesystem**: Provides secure, path-contained file operations (`PathGuard`) for staging answer files, ISOs, and reading logs.
10. **Bridge Health & Lifecycle**: Provides live health checks (`bridge.health`), dynamic capability discovery (`bridge.capabilities`), and request cancellation tokens.

### 3.4 Host Bridge Security Guardrails
- **No Arbitrary Command Execution**: The bridge does **not** expose a general-purpose "exec arbitrary command" endpoint. Only explicit, whitelisted hypervisor and diagnostic tools are exposed.
- **Request Deadlines & Cancellation**: Every bridge request carries a strict deadline; if the client disconnects or issues a cancel notification, the bridge immediately cancels the underlying operation.
- **Strict Path Containment**: All file operations processed by the bridge must satisfy `PathGuard` confinement against `allowed_roots`.

---

## 4. Unified Tool Interface Across All Deployments

Regardless of whether the server runs in Native Windows mode or Docker mode:

1. **Identical Surface**: All 131 tool names, parameter names, types, descriptions, and JSON Schemas remain 100% identical.
2. **Identical Error Taxonomy**: Consistent error codes (`ERR_VM_LOCKED`, `ERR_READ_ONLY_MODE`, `ERR_PATH_TRAVERSAL`, `ERR_UNAUTHORIZED_HOST_EXECUTION`, `ERR_CONFIRMATION_REQUIRED`).
3. **Structured Unsupported-Capability Responses**:
   - If a specific capability cannot be fulfilled in a given environment (for example, Win32 GUI automation called in Docker without an active Host Bridge pairing), the server **never returns simulated success**.
   - It returns a structured `ERR_UNSUPPORTED_CAPABILITY` error detailing the missing prerequisite and exact remediation:

```json
{
  "success": false,
  "error": {
    "code": "ERR_UNSUPPORTED_CAPABILITY",
    "category": "CAPABILITY",
    "message": "Win32 GUI desktop automation requires an active Windows Host Bridge connection in interactive user session.",
    "details": {
      "requested_operation": "gui_click",
      "deployment_mode": "docker",
      "host_bridge_status": "disconnected"
    },
    "remediation": "Start the Windows Host Bridge in your Windows desktop session ('python -m vmware_mcp.bridge') and configure the pairing token."
  }
}
```

---

## 5. Dual Control System: Headless vs GUI Arbitration

Every applicable virtual machine operation is architected with dual control pathways:

```mermaid
flowchart TD
    Operation["Requested VM Operation<br/>(e.g., Power State, Inspect Screen, Send Input)"]
    Arbitrator{"Backend Arbitrator<br/>(Check Prerequisites & Live Capabilities)"}
    
    subgraph Headless_Pathways ["Headless Control Layer (Primary / Default)"]
        H_CLI["Hypervisor CLI<br/>(vmcli, vmrun, dictTool)"]
        H_REST["VMware REST API<br/>(vmrest.exe)"]
        H_TOOLS["VMware Tools<br/>(vmtoolsd VIX Interface)"]
        H_NET["Network Remoting<br/>(SSH / WinRM)"]
        H_VNC["RFB / VNC Socket<br/>(Hypervisor Framebuffer)"]
    end

    subgraph GUI_Pathways ["GUI Control Layer (Interactive Fallback / Specialized)"]
        G_MKS["vmcli MKS Capture<br/>(Headless Framebuffer PNG)"]
        G_WIN32["Win32 Desktop Windows<br/>(FindWindow, PrintWindow)"]
        G_UIA["Windows UI Automation<br/>(Inspect Dialogs & Controls)"]
        G_INPUT["HID Virtual Injection<br/>(SendInput, Scancodes)"]
        G_CLIP["Windows Clipboard<br/>(Text / Bitmap Exchange)"]
    end

    Operation --> Arbitrator
    Arbitrator -->|Headless Preferred / Available| Headless_Pathways
    Arbitrator -->|GUI Required / Modal Dialog / BIOS Boot| GUI_Pathways
```

### Control Pathway Arbitration Matrix:

| Operation Category | Headless Control Mechanism | GUI Control Mechanism | Selection & Fallback Logic |
| :--- | :--- | :--- | :--- |
| **Power Lifecycle** | `vmrun start ... nogui`, `vmrun stop` | `vmware.exe -x`, GUI window close | Prefer Headless; fallback to GUI spawn when visual desktop requested (`headless=False`). |
| **Configuration** | `dictTool.exe`, `VMXConfigEngine` | VMware Workstation VM Settings Dialog (UIA) | 100% Headless via `dictTool`; GUI editing disallowed to prevent file locking conflicts. |
| **Display Capture** | `vmcli MKS captureScreenshot` (framebuffer) | Win32 `PrintWindow` / Desktop Window Grab | Prefer Headless MKS (works without guest login); fallback to Win32 window grab if MKS fails. |
| **Keyboard Injection** | VMware Tools `typeKeystrokesInGuest` | `vmcli MKS sendKeySequence`, Win32 `SendInput` | Prefer MKS scancodes (works in BIOS/GRUB); fallback to VMware Tools inside guest OS. |
| **Mouse Interaction** | In-guest script automation | Win32 `SendInput` / Window Coordinate Mapping | Prefer in-guest automation; fallback to GUI click for OS installer buttons. |
| **Guest Commands** | VMware Tools (`runProgramInGuest`), SSH, WinRM | GUI Terminal typing + screenshot OCR | 100% Headless via Tools or SSH; GUI fallback only for rescue shells without network/tools. |
| **File Transfers** | `CopyFileFromHostToGuest`, Shared Folders | Clipboard text paste / Base64 script injection | Prefer Headless binary transfer; fallback to clipboard injection if tools offline. |

---

## 6. Dynamic Capability Registry

The MCP server maintains an active, self-introspecting Capability Registry exposed via `vmware_get_capabilities`:

### Registry Data Structure:
```json
{
  "deployment_mode": "native", // "native" | "docker"
  "hypervisor": {
    "product": "VMware Workstation Pro",
    "version": "25.0.1",
    "build": "25219725",
    "release_series": "25H2",
    "is_supported": true,
    "install_path": "C:\\Program Files (x86)\\VMware\\VMware Workstation"
  },
  "host": {
    "os": "Windows 11 (10.0.22631)",
    "whp_mode": true,
    "hyperv_active": true,
    "interactive_desktop": true,
    "user_session_id": 1
  },
  "host_bridge": {
    "status": "connected", // "connected" | "disconnected" | "in_process"
    "version": "1.0.0",
    "transport": "named_pipe", // "named_pipe" | "authenticated_http"
    "capabilities": [
      "win32_window_management",
      "mks_screenshot",
      "hid_input_injection",
      "clipboard_sync",
      "ui_automation",
      "host_service_control"
    ]
  },
  "available_backends": {
    "vmrun": true,
    "vmcli": true,
    "dict_tool": true,
    "vdiskmanager": true,
    "vmrest": false,
    "vnc": true,
    "win32_gui": true
  },
  "operational_modes": {
    "read_only": false,
    "confirmation_required": true,
    "path_containment_enforced": true
  },
  "total_registered_tools": 131
}
```

---

## 7. Security Architecture & Threat Model

```
┌────────────────────────────────────────────────────────┐
│                   AI MCP Client / Agent                │
│         (External LLM, Antigravity, Claude, Codex)     │
└───────────────────────────┬────────────────────────────┘
                            │ MCP Protocol (JSON-RPC 2.0 / stdio / HTTP)
┌───────────────────────────▼────────────────────────────┐
│         Universal VMware MCP Core Security Engine      │
│  [PermissionController] [PathGuard] [HostGuard]        │
│  [SecretRedactor]       [CredentialVault]              │
└─────────────┬────────────────────────────┬─────────────┘
              │ Direct In-Process (Native) │ Authenticated IPC (Docker)
              │                            │ [HMAC / Pairing Token]
┌─────────────▼─────────────┐ ┌────────────▼─────────────┐
│  Native Windows Execution │ │    Windows Host Bridge   │
│  (Subprocess shell=False) │ │    (User Session 1+)     │
└─────────────┬─────────────┘ └────────────┬─────────────┘
              │                            │
┌─────────────▼────────────────────────────▼─────────────┐
│           VMware Workstation 25H2 Hypervisor           │
│        (vmcli, vmrun, dictTool, vdiskmanager)          │
└────────────────────────────────────────────────────────┘
```

### Core Security Guarantees:
1. **Container-to-Host Authentication**: Docker-to-Host Bridge communication requires a shared machine-bound pairing secret and HMAC-SHA256 signatures with timestamp anti-replay verification (5-minute tolerance window).
2. **Zero Arbitrary Host Execution**: Neither the MCP Server nor the Host Bridge allows arbitrary command strings. Only explicitly whitelisted hypervisor and diagnostic binaries can be spawned.
3. **Command Injection Immunity**: Subprocesses are spawned exclusively via argument vectors (`List[str]`) with `shell=False`.
4. **PathGuard Directory Confinement**: All file paths (VMX, VMDK, ISO, logs) are canonicalized, checked for null-byte poisons (`\x00`), protected against Windows legacy DOS device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`), and constrained within `allowed_roots`.
5. **Critical Root Deletion Defense**: Impossible to delete host root folders (`C:\`, `C:\Windows`, `C:\Program Files`, user profile directories).
6. **Encrypted In-Guest Credential Vault**: Guest OS passwords stored with AES-GCM machine-bound encryption; never leaked into LLM context prompts or audit logs.
7. **Automated Secret Scrubbing**: `SecretRedactor` recursively redacts credentials, private keys, and authorization headers from all logs, error objects, and tool returns.

---

## 8. Portability & Component Decoupling

The codebase enforces strict modular boundaries:
- **`vmware_mcp.core`**: Pure hypervisor logic, VMX parsers, state machines, and hardware algorithms. Zero dependency on MCP SDK or transport protocols.
- **`vmware_mcp.bridge`**: Standalone, versioned Windows Host Bridge module capable of running as an independent daemon or in-process.
- **`vmware_mcp.server`**: Protocol adapters exposing tools and resources over stdio or Streamable HTTP/SSE.
- **Zero AI Framework Coupling**: Completely independent of Google GenAI SDK, Anthropic SDK, LangChain, or Codex client packages. Any standard MCP client connects seamlessly.

---

## 9. Cross-Platform Desktop Hypervisor Architecture (Phases 12, 13, 14 & 15)

Beginning in Phase 12 and fully realized across Phases 13 and 14, the platform implements a 3-tier decoupling architecture supporting Windows, Linux, and macOS (VMware Fusion) as native first-class host operating systems:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                       Universal MCP Core & Unified Tool Surface                        │
│             (131 Agnostic MCP Tools, FastMCP Server, JSON-RPC 2.0 / HTTP)              │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                  ┌─────────────────────────┴─────────────────────────┐
                  ▼                                                   ▼
┌───────────────────────────────────────┐   ┌────────────────────────────────────────────┐
│           Host OS Adapters            │   │            Hypervisor Adapters             │
│          (`vmware_mcp.host`)          │   │         (`vmware_mcp.hypervisor`)          │
├───────────────────────────────────────┤   ├────────────────────────────────────────────┤
│ • WindowsHostAdapter:                 │   │ • WorkstationWindowsBackend:               │
│   - Win32 APIs & OpenInputDesktop     │   │   - C:\Program Files\VMware...             │
│   - sc.exe Service Control            │   │   - AppData/Roaming inventory.vmls         │
│   - PowerShell NetAdapter             │   │   - ProgramData vmnet*.conf                │
│   - Windows Credential Manager        │   │   - vmrun.exe -T ws                        │
│ • LinuxHostAdapter:                   │   │ • WorkstationLinuxBackend:                 │
│   - systemd (systemctl query)         │   │   - /usr/bin, /usr/lib/vmware              │
│   - /proc, loginctl, D-Bus            │   │   - ~/.vmware/inventory.vmls               │
│   - iproute2 (ip -json addr)          │   │   - /etc/vmware/config & vmnet*            │
│   - Secret Service / keyring          │   │   - vmrun -T ws (ELF binary)               │
│   - dpkg / rpm / pacman               │   │   - VMRestManager daemon ctrl              │
│ • DarwinHostAdapter:                  │   │ • FusionMacOSBackend:                      │
│   - Apple Silicon (arm64 vs x86_64)   │   │   - /Applications/VMware Fusion.app        │
│   - launchctl list (com.vmware.*)     │   │   - ~/Library/.../vmInventory              │
│   - ScreenSaverEngine lock detection  │   │   - .vmwarevm package directory resolution │
│   - BSD ifconfig network parsing      │   │   - vmrun -T fusion (Mach-O binary)        │
│   - macOS Keychain Services           │   │   - ArchitectureValidator (ISA boundary)   │
│   - TCC Privacy Checks (AX/ScreenRec) │   │   - VMRestManager daemon ctrl              │
└───────────────────┬───────────────────┘   └─────────────────────┬──────────────────────┘
                    │                                             │
                    └───────────────────────┬─────────────────────┘
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        Native GUI & Display Automation Layer                           │
│                                 (`vmware_mcp.gui`)                                     │
├───────────────────────────┬────────────────────────────┬───────────────────────────────┤
│     Windows Subsystem     │      Linux Subsystem       │        macOS Subsystem        │
├───────────────────────────┼────────────────────────────┼───────────────────────────────┤
│ • Win32 Window Traversal  │ • Display Server Detection:│ • Window Discovery:           │
│ • SendInput & Scancodes   │   - X11 vs Wayland vs Head │   - AppleScript (osascript)   │
│ • PrintWindow & GDI Frame │ • Desktop Environments:    │ • Input Injection:            │
│ • Win32 Shared Clipboard  │   - KDE Plasma, GNOME Shell│   - AppleScript System Events │
│                           │ • Input Injection:         │   - cliclick coordinate click │
│                           │   - X11: xdotool, xclip    │ • Clipboard Sync:             │
│                           │   - Wayland: ydotool, wl-* │   - pbcopy / pbpaste          │
│                           │ • Viewport Capture:        │ • Screen Capture:             │
│                           │   - X11: maim, import      │   - screencapture -x -l <wid> │
│                           │ • MKS Direct Framebuffer   │ • MKS Direct Framebuffer:     │
│                           │   - vmcli direct screenshot│   - vmcli MKS screenshot      │
└───────────────────────────┴────────────────────────────┴───────────────────────────────┘
```

### Key Platform Architectural Guarantees:
1. **First-Class Native Implementations**: Linux Workstation is operated through direct ELF binaries (`/usr/bin/vmrun`, `/usr/bin/vmware`, `/usr/bin/vmware-vdiskmanager`, `/usr/lib/vmware/bin/dictTool`) and macOS Fusion is operated through native Mach-O binaries (`Contents/Public/vmrun -T fusion`, `Contents/Library/vmrest`, `Contents/Library/vmware-vdiskmanager`, `Contents/Library/vnetlib`). Neither relies on translation wrappers or emulated layers.
2. **Strict Apple Silicon Hardware Boundaries**: `ArchitectureValidator` identifies host CPU ISA (`arm64` vs `x86_64`) and guest architecture from VMX metadata (`guestOS`, `virtualHW.architecture`). It rejects x86 guests on Apple Silicon hosts with `ERR_ARCHITECTURE_INCOMPATIBLE`, preventing kernel panics and hypervisor crashes.
3. **Seamless macOS VM Directory Bundles (`.vmwarevm`)**: Bundle directories are natively recognized and resolved to the contained `.vmx` configuration file across discovery, inventory, lifecycle, and hardware modification tools.
4. **macOS TCC Privacy Framework Compliance**: `MacOSGUIController` performs pre-flight verification of Accessibility (`AXIsProcessTrusted`) and Screen Recording (`CGPreflightScreenCaptureAccess`) permissions, raising `ERR_MACOS_PERMISSION_DENIED` with actionable user guidance if permissions are missing.
5. **Display Server Awareness (X11 vs Wayland)**: On Linux, `LinuxGUIController` evaluates `XDG_SESSION_TYPE`, `WAYLAND_DISPLAY`, and `DISPLAY`, selecting appropriate tools (`xdotool`/`maim` on X11, `ydotool`/`grim` on Wayland).
6. **Init System Parity**: Real-time service inspection queries systemd units on Linux, Win32 Service Manager on Windows, and `launchctl list` on macOS.
7. **Unified Credential Security**: Credentials utilize Windows Credential Manager on Windows, Secret Service/keyring on Linux, and macOS Keychain Services on Darwin.
8. **Universal Tool Surface Invariance**: All 131 tool signatures remain 100% identical and compatible across Windows, Linux, macOS, and containerized deployments.

---

## 10. Cross-Platform Distribution and Deployment Architecture (Phase 15)

Phase 15 establishes an automated, non-elevated cross-platform distribution system for Windows, Linux, macOS, and Docker:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                      Distribution & Client Integration Architecture                    │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
        ┌───────────────────────────────────┼───────────────────────────────────┐
        ▼                                   ▼                                   ▼
┌───────────────────────────────┐   ┌───────────────────────────────┐   ┌───────────────────────────────┐
│     Pre-Flight Doctor         │   │   Client Config Generator     │   │   Non-Elevated User Daemon    │
│    (`vmware_mcp.doctor`)      │   │ (`vmware_mcp.client_config`)  │   │(`vmware_mcp.service_installer`)│
├───────────────────────────────┤   ├───────────────────────────────┤   ├───────────────────────────────┤
│ • Host OS & ISA Validation    │   │ • Google Antigravity          │   │ • Linux: systemd user unit    │
│ • Python 3.10+ & Virtualenv   │   │ • OpenAI Codex                │   │   (~/.config/systemd/user/)   │
│ • Hypervisor & CLI Binaries   │   │ • Claude Code & Desktop       │   │ • macOS: LaunchAgent plist    │
│ • Background Services Status  │   │ • Generic JSON-RPC Manifests  │   │   (~/Library/LaunchAgents/)   │
│ • GUI & TCC Privacy Checks    │   │ • Safe JSON file merging      │   │ • Windows: User Startup batch │
│ • Docker Companion Pairing    │   │ • Dual Transport (stdio/HTTP) │   │   (%APPDATA%/.../Startup/)    │
└───────────────────────────────┘   └───────────────────────────────┘   └───────────────────────────────┘
```

### Core Distribution Guarantees:
1. **Zero Silent Elevation**: All components install and run within non-elevated user space (`~/.local`, `~/Library`, `%APPDATA%`). No `sudo` or Administrator privileges are silently requested.
2. **Interactive Session Integrity**: GUI automation is explicitly restricted to interactive desktop user sessions (never Session 0 or headless root daemons).
3. **Safe Multi-Client Merging**: The configuration generator dynamically discovers standard client paths and updates or appends the VMware server entry without destroying or modifying existing client-configured tools.
4. **Standalone Portability**: PyInstaller specifications (`server.spec`, `bridge.spec`) allow generating standalone self-contained binaries for environments where Python runtimes cannot be installed.
