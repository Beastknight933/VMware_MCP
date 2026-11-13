# WINDOWS HOST BRIDGE: SYSTEM ARCHITECTURE & OPERATOR GUIDE
## Native Interactive Session Daemon for Universal VMware Workstation MCP

The **Windows Host Bridge** is a native Windows daemon application that executes inside the logged-in user's interactive desktop session (Session 1+). It acts as the secure, authenticated hardware and GUI abstraction layer connecting the Universal VMware Workstation Model Context Protocol (MCP) Server to host-level Win32 graphics, virtual HID input, hypervisor processes, Windows services, host networking, and path-confined filesystems.

---

## 1. Architectural Blueprint & Session Isolation

```mermaid
flowchart TD
    subgraph Client_Layer ["MCP Client Layer"]
        Client["AI Agent / MCP Client<br/>(Google Antigravity, Claude Code, OpenAI Codex)"]
    end

    subgraph MCP_Server ["Universal VMware MCP Server"]
        MCP["MCP Server Runtime<br/>(Native Python or Docker Container)"]
    end

    subgraph Host_Bridge_Process ["Windows Host Bridge (Interactive User Session 1+)"]
        Server["WindowsHostBridgeServer Daemon<br/>(vmware_mcp.bridge / vmware-host-bridge.exe)"]
        
        subgraph IPC_Transports ["Dual IPC Transports"]
            Pipe["Windows Named Pipe<br/>\\\\.\\pipe\\vmware_mcp_bridge"]
            HTTP["Authenticated Local HTTP<br/>127.0.0.1:8698"]
        end

        subgraph Subsystem_Handlers ["Bridge Subsystem Handlers"]
            GUI["GUI & Viewport Handler<br/>(Win32, MKS Viewport, SendInput, DWM, Clipboard)"]
            PROC["Process & Services Handler<br/>(vmware-vmx.exe, VMnetDHCP, NAT, sc.exe)"]
            NET["Network Handler<br/>(VMnet Adapters, DHCP Leases, NAT Config)"]
            SYS["System & File Proxy Handler<br/>(Telemetry, PathGuard Confinement)"]
            VMW["VMware CLI Handler<br/>(HostGuard Whitelist Execution)"]
        end
    end

    subgraph Windows_Desktop ["Interactive Windows Desktop Environment"]
        DWM["Desktop Window Manager (DWM)"]
        VMUI["VMware Workstation GUI<br/>(vmware.exe - VMUIFrame)"]
        MKS["Guest Display Surface<br/>(MKSEmbedded / ViewPort)"]
    end

    Client <-->|stdio or HTTP/SSE| MCP
    MCP <-->|Named Pipe (Native Mode)| Pipe
    MCP <-->|HTTP/HMAC (Docker Mode)| HTTP
    Pipe --> Server
    HTTP --> Server
    Server --> Subsystem_Handlers

    GUI --> DWM
    GUI --> VMUI
    GUI --> MKS
```

### Why Session 0 Isolation Requires a User-Session Daemon
Starting with Windows Vista, Microsoft implemented **Session 0 Isolation**, separating Windows Services (Session 0) from interactive user desktops (Session 1, 2, ...). Windows Services running in Session 0 cannot:
1. Enumerate or interact with desktop window handles (`FindWindow`, `EnumWindows`).
2. Capture desktop or window screen pixels (`PrintWindow`, GDI `BitBlt`).
3. Inject hardware-level keyboard or mouse input (`SendInput`, `mouse_event`, `keybd_event`).
4. Access or manipulate the Windows clipboard (`OpenClipboard`).

The Windows Host Bridge daemon **strictly runs as an interactive user-session process (Session 1+)**. If launched under Session 0, it logs a critical warning and returns structured `ERR_SESSION_ZERO_ISOLATION` errors for any requested GUI operations.

---

## 2. Authentication & Security Model

The bridge implements a defense-in-depth security model designed to prevent privilege escalation or unauthorized remote control:

### 2.1 Machine-Bound Pairing Token
- On first startup, the bridge generates a cryptographically secure 256-bit token (`secrets.token_hex(32)`) and saves it to `%LOCALAPPDATA%\.vmware_mcp\bridge_token.json`.
- The token file is restricted to the current user's Windows SID.
- An explicit token can be specified via the `--token <hex>` CLI flag or `VMWARE_MCP_BRIDGE_TOKEN` environment variable.

### 2.2 HMAC-SHA256 Request Signing & Anti-Replay Protection
When communicating over HTTP (e.g. from a container), every request envelope is signed using HMAC-SHA256:
- Headers:
  - `X-Bridge-Timestamp`: Unix epoch integer timestamp in seconds.
  - `X-Bridge-Signature`: `HMAC-SHA256(token, "<timestamp>:<raw_body>")`.
  - `X-Bridge-Token`: Pairing token (or `Authorization: Bearer <token>`).
- Anti-Replay Window: The bridge rejects any request where `|current_time - timestamp| > 60` seconds with `ERR_UNAUTHORIZED`.

### 2.3 Strict Command Confinement (No Arbitrary PowerShell)
The bridge explicitly **prohibits** arbitrary shell script or PowerShell execution. Commands can only be executed through:
1. `vmware.execute`: Strictly validates target binaries against the `HostGuard` whitelist (`vmrun.exe`, `vmcli.exe`, `dictTool.exe`, `vmware-vdiskmanager.exe`, `vmss2core.exe`, `mkisofs.exe`).
2. `process.control_service`: Strictly validates target service names against the approved VMware services (`VMAuthdService`, `VMnetDHCP`, `VMware NAT Service`, `VMUSBArbService`).

### 2.4 Path Confinement (`PathGuard`)
All host file operations (`system.file_read`, `system.file_write`, `system.file_stat`, `system.file_list`, `system.file_delete`) are confined to `PathGuard` approved roots (`allowed_roots`). Any attempt to access system binaries or files outside authorized directories is rejected with `ERR_SECURITY_VIOLATION`.

---

## 3. Installation & Startup Options

### Option A: Python Module (Development Mode)
Run directly from the repository within an activated Python virtual environment:
```powershell
# Standard startup (HTTP + Named Pipe)
python -m vmware_mcp.bridge

# Development mode (verbose debug logs)
python -m vmware_mcp.bridge --dev

# Custom bind port and explicit token
python -m vmware_mcp.bridge --port 8698 --token "my-secure-token-1234567890abcdef"

# Named Pipe only (no HTTP)
python -m vmware_mcp.bridge --no-http
```

### Option B: Standalone Windows Executable
A self-contained Windows executable `vmware-host-bridge.exe` can be compiled using PyInstaller:
```powershell
python tools/build_bridge_exe.py
```
This produces `dist/vmware-host-bridge.exe` which requires no installed Python runtime.

### Option C: Automatic Startup on User Logon
To ensure the bridge is always active when the user logs into Windows:

#### Method 1: Windows Startup Folder
1. Press `Win + R`, type `shell:startup`, and press Enter.
2. Create a shortcut to `vmware-host-bridge.exe` (or a `.bat` script running `python -m vmware_mcp.bridge`).

#### Method 2: Windows Task Scheduler
Create a scheduled task triggered on **"At log on of any user"** with setting **"Run only when user is logged on"**:
```powershell
$action = New-ScheduledTaskAction -Execute "C:\Users\<user>\Documents\GitHub\VMware_MCP\dist\vmware-host-bridge.exe"
$trigger = New-ScheduledTaskTrigger -AtLogOn
Register-ScheduledTask -Action $action -Trigger $trigger -TaskName "VMwareMCPHostBridge" -Description "Universal VMware MCP Windows Host Bridge"
```

---

## 4. Subsystem Capabilities & GUI Automation

### 4.1 Multi-VM Surface Identification
VMware Workstation can display multiple virtual machines in separate windows or in tabs within a single `VMUIFrame` frame. The bridge implements `gui.resolve_vm_surface`:
1. Resolves VM display name from `.vmx` or inventory.
2. Scans all visible top-level windows of class `VMUIFrame` or matching titles.
3. Recursively enumerates child windows to locate the embedded MKS display viewport handle (`MKSEmbedded`, `VMUIView`, `ViewPort`).
4. Extracts the client dimensions and absolute desktop screen coordinates of the guest display surface.
5. Returns `VMDisplaySurfaceInfo` with handles and bounding boxes.

### 4.2 Foolproof Window Activation
Windows prevents background applications from stealing foreground focus without active user interaction. The bridge bypasses this limitation using:
1. `AttachThreadInput`: Attaches the bridge thread's input queue to the target window's thread queue.
2. `VK_MENU` (Alt key) pulse: Signals Windows that user interaction occurred.
3. `ShowWindow(hwnd, SW_RESTORE)`: Restores the window if minimized.
4. `SetForegroundWindow(hwnd)`: Elevates window to the active desktop foreground.
5. `SetFocus(viewport_hwnd)`: Focuses the MKS guest display surface directly.

### 4.3 Multi-Tiered Screenshot Engine
Capturing screenshots operates across three resilient tiers:
1. **Tier 1 — Hypervisor Direct Framebuffer (`mks`)**: `vmcli.exe "<vmx>" MKS captureScreenshot "<out.png>"`. Headless, OS-agnostic, captures bootloader/BIOS screens even when the window is hidden.
2. **Tier 2 — Win32 Window Surface (`win32`)**: Captures the `MKSEmbedded` window using `PrintWindow(viewport_hwnd, hdc, PW_RENDERFULLCONTENT)`. Works even if the window is partially obscured by other applications.
3. **Tier 3 — In-Guest VMware Tools (`tools`)**: `vmrun captureScreen` hooks into active in-guest X11/Desktop sessions.

---

## 5. Complete JSON-RPC 2.0 Method Reference

### Meta & Diagnostics
| Method | Parameters | Returns | Description |
| :--- | :--- | :--- | :--- |
| `bridge.ping` | None | `{status, uptime_seconds, session_id, is_interactive, server_version}` | Health check. |
| `bridge.capabilities` | None | `{protocol_version, deployment_mode, subsystems, supported_methods}` | Feature discovery matrix. |
| `bridge.cancel` | `request_id` | `{cancelled, request_id}` | Cancels an in-flight operation. |

### GUI & Display Subsystem
| Method | Parameters | Description |
| :--- | :--- | :--- |
| `gui.list_windows` | None | Enumerate all VMware top-level windows. |
| `gui.resolve_vm_surface` | `identifier` | Identify the window and guest display viewport for a VM. |
| `gui.focus_vm` | `identifier` | Bring target VM window to foreground and focus viewport. |
| `gui.set_window_state` | `hwnd, state` | Change window state (`restore`, `minimize`, `maximize`, `fullscreen`). |
| `gui.capture_screen` | `vmx_path, output_path, backend, prefer_mks, include_base64` | Capture guest screen frame with multimodal base64. |
| `gui.send_keys` | `vmx_path, text, keys, hwnd` | Inject keystrokes or key chords via MKS / SendInput. |
| `gui.send_mouse` | `vmx_path, action, x, y, button, scroll_delta` | Inject mouse actions relative to the guest display surface. |
| `gui.clipboard_read` | None | Read host clipboard text with retry loop. |
| `gui.clipboard_write` | `text` | Set host clipboard text. |
| `gui.clipboard_clear` | None | Clear host clipboard. |
| `gui.get_display_state` | `vmx_path` | Query display metrics, VNC config, and resolution. |

### Process & Service Subsystem
| Method | Parameters | Description |
| :--- | :--- | :--- |
| `process.list_hypervisor` | None | Enumerate running VMware processes and sessions. |
| `process.inspect_vm_process`| `vmx_path` | Locate `vmware-vmx.exe` process hosting a specific VM. |
| `process.service_status` | `service_name` | Query state of VMware Windows services. |
| `process.control_service` | `service_name, action` | Start, stop, or restart approved VMware services (`sc.exe`). |

### System & Filesystem Subsystem
| Method | Parameters | Description |
| :--- | :--- | :--- |
| `system.host_info` | None | Query host OS, architecture, and session ID. |
| `system.read_dhcp_leases` | None | Read active IP leases from `vmnetdhcp.leases`. |
| `system.file_exists` | `file_path` | Test existence within `PathGuard` roots. |
| `system.file_stat` | `file_path` | Query file metadata within `PathGuard` roots. |
| `system.file_list` | `dir_path` | Enumerate directory contents within `PathGuard` roots. |
| `system.file_read` | `file_path, max_bytes` | Read file content within `PathGuard` roots. |
| `system.file_write` | `file_path, content, overwrite` | Write file within `PathGuard` roots. |
| `system.file_delete` | `file_path` | Delete file within `PathGuard` roots. |

### Network Subsystem
| Method | Parameters | Description |
| :--- | :--- | :--- |
| `network.list_adapters` | None | Discover host VMnet virtual network adapters. |
| `network.get_nat_config` | None | Query port forwarding rules and NAT gateway settings. |
| `network.test_connectivity`| `target_ip, count` | Test host-to-guest ICMP ping connectivity. |

---

## 6. Troubleshooting & Diagnostics

### 1. `ERR_SESSION_ZERO_ISOLATION` (-32006)
- **Symptom**: Bridge returns error indicating Windows Session 0 isolation.
- **Cause**: The bridge was started as a Windows Service (Session 0) or by a service manager.
- **Remediation**: Run the bridge from an interactive user session (Session 1+). Configure startup via Task Scheduler or Startup folder with "Run only when user is logged on".

### 2. `ERR_UNAUTHORIZED` (-32002)
- **Symptom**: Requests return HTTP 401 or Named Pipe authorization failure.
- **Cause**: Mismatched pairing token or expired HMAC signature timestamp.
- **Remediation**: Verify `VMWARE_MCP_BRIDGE_TOKEN` matches the token displayed on the bridge startup banner. Ensure host and client clocks are synchronized within 60 seconds.

### 3. `ERR_WINDOW_NOT_FOUND`
- **Symptom**: `gui.focus_vm` or `gui.resolve_vm_surface` cannot find window.
- **Cause**: The VM is running headlessly (`nogui`) or VMware Workstation GUI is not open.
- **Remediation**: Use the `vm_open_gui` MCP tool to open the VM in the desktop console.

### 4. Named Pipe Connection Error (Error code 2)
- **Symptom**: Named pipe client receives `ERROR_FILE_NOT_FOUND`.
- **Cause**: The Host Bridge daemon is not running.
- **Remediation**: Launch the bridge daemon on the Windows desktop: `python -m vmware_mcp.bridge`.
