# CROSS-DEPLOYMENT PARITY & VALIDATION REPORT: PHASE 11
## Comprehensive Audit: Native Windows vs Docker Container Deployment

This report details the cross-deployment validation audit conducted between the **Native Windows reference deployment** and the **Docker containerized deployment** of the **Universal VMware Workstation MCP Server**.

---

## 1. Executive Summary

- **Total Test Cases Executed**: 199 automated integration & unit tests
- **Overall Suite Pass Rate**: **100% (199 passed in 56.81s)**
- **Logical MCP Tool Surface Parity**: **100% Identical** across Native and Docker (all 131 tools registered with identical JSON schemas and parameters).
- **Physical Execution Parity**:
  - Headless hypervisor control (`vmrun nogui`, `dictTool`, `vdiskmanager`, `mkisofs`, VMX parsers, VMSD snapshot trees, audit logging, PathGuard security boundaries): **100% Parity**.
  - Host-dependent subsystems (Win32 window targeting, hardware scancode injection, desktop clipboard sync, VMnet network driver enumeration, Windows service supervisor): Fully operational in Docker via the **authenticated Windows Host Bridge** over HTTP with HMAC-SHA256 request signing.
  - When disconnected from the Host Bridge, Docker mode strictly enforces **No Simulated Success** and returns structured `ERR_UNSUPPORTED_CAPABILITY` with diagnostic guidance and remediation steps.

---

## 2. Comprehensive Test & Parity Matrix

| # | Subsystem / Operation Category | Native Windows Result | Docker + Bridge Result | Docker Standalone (No Bridge) | Host Bridge Dependency | Required Permissions | Actual Result | Empirical Failure Reason (If Bridge Absent) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **MCP Initialization** | ✅ Success (200 OK) | ✅ Success (200 OK) | ✅ Success (200 OK) | None | Unprivileged User | Identical protocol handshake | None |
| **2** | **Tool Discovery** | ✅ 131 Tools Discovered | ✅ 131 Tools Discovered | ✅ 131 Tools Discovered | None | Unprivileged User | 100% schema parity | None |
| **3** | **Capability Discovery** | ✅ `mode=native_windows`, `host_bridge=in_process` | ✅ `mode=docker`, `host_bridge=configured` | ✅ `mode=docker`, `host_bridge=disconnected` | None | Unprivileged User | Dynamically reflects environment | None |
| **4** | **VMware Version Detection** | ✅ Reads Registry & Binaries | ✅ Proxies via Bridge or host mount | ⚠️ Degraded if host paths unmounted | Optional | Unprivileged Read | 25.0.1 (build 25219725, 25H2) detected | `ERR_VMWARE_NOT_FOUND` if host paths unmounted |
| **5** | **VM Inventory Enumeration** | ✅ Reads `inventory.vmls` | ✅ Proxies via Bridge / volume | ⚠️ Limited to mounted VM folders | Optional | User Read | Full VM inventory listed | `ERR_NOT_FOUND` if `inventory.vmls` unmapped |
| **6** | **VM Lifecycle & Power** | ✅ Full control (`vmrun`) | ✅ Full control (via Bridge) | ❌ Unsupported without CLI | Required in Container | User / WHP | Power on/off/suspend/resume verified | `ERR_UNSUPPORTED_CAPABILITY: vmrun` |
| **7** | **Snapshot Management** | ✅ Full control (`vmrun` + `.vmsd`) | ✅ Full control (via Bridge) | ⚠️ Direct `.vmsd` read only | Optional for tree, Required for mutate | User Read/Write | Tree parsed, snapshots created/reverted | `ERR_UNSUPPORTED_CAPABILITY` on mutate |
| **8** | **Hardware Inspection** | ✅ Full direct VMX parse | ✅ Full direct VMX parse | ✅ Full direct VMX parse | None (if VMX mounted) | User Read | CPU, RAM, NVMe, SATA, EFI, vTPM verified | None (VMX parsed directly) |
| **9** | **Configuration Modification** | ✅ `dictTool` + VMX engine | ✅ `dictTool` via Bridge | ⚠️ Direct VMX edit while VM off | Optional | User Write | Safe mutations & powered-off checks verified | `ERR_UNSUPPORTED_CAPABILITY: dictTool` |
| **10** | **Guest Commands Execution** | ✅ `vmrun -gu -gp` | ✅ Executed via Bridge | ❌ No hypervisor driver access | Required in Container | Valid Guest OS Credentials | Linux & Windows guest execution verified | `ERR_UNSUPPORTED_CAPABILITY: vmrun` |
| **11** | **In-Guest File Transfers** | ✅ `CopyFileHostToGuest` | ✅ File streaming via Bridge | ❌ No direct guest socket | Required in Container | Valid Guest OS Credentials | Bidirectional transfers verified | `ERR_UNSUPPORTED_CAPABILITY: vmrun` |
| **12** | **GUI Screenshots (MKS)** | ✅ Direct framebuffer grab | ✅ Proxied via Bridge | ❌ No host memory surface access | Required in Container | Interactive Session 1+ | Framebuffer captured without DWM | `ERR_UNSUPPORTED_CAPABILITY: windows_host_bridge` |
| **13** | **GUI Screenshots (Win32)**| ✅ `PrintWindow(PW_RENDERFULLCONTENT)` | ✅ Win32 grab via Bridge | ❌ No host DWM access | Required in Container | Interactive Session 1+ (Unlocked) | Viewport and main window captured | `ERR_DESKTOP_LOCKED` or `ERR_UNSUPPORTED_CAPABILITY` |
| **14** | **GUI Input (Keyboard)** | ✅ Scancode `SendInput` / vmcli | ✅ Proxied via Bridge | ❌ No host HID queue access | Required in Container | Interactive Session 1+ (Unlocked) | Hardware scancodes & text typed | `ERR_DESKTOP_LOCKED` or `ERR_UNSUPPORTED_CAPABILITY` |
| **15** | **GUI Input (Mouse)** | ✅ Relative viewport click/scroll | ✅ Proxied via Bridge | ❌ No host cursor access | Required in Container | Interactive Session 1+ (Unlocked) | Coordinates mapped to MKSEmbedded | `ERR_DESKTOP_LOCKED` or `ERR_UNSUPPORTED_CAPABILITY` |
| **16** | **Clipboard Synchronization** | ✅ Win32 Clipboard API | ✅ Proxied via Bridge | ❌ Isolated container clipboard | Required in Container | Interactive Session 1+ | Read, write, clear with retry verified | `ERR_UNSUPPORTED_CAPABILITY: windows_host_bridge` |
| **17** | **Virtual Networking (VMnet)**| ✅ `vnetlib64` + Registry | ✅ Enumerated via Bridge | ❌ Container sees only eth0 | Required in Container | Windows Admin (for changes) | VMnet0, 1, 8, DHCP leases enumerated | `ERR_UNSUPPORTED_CAPABILITY: host_network` |
| **18** | **Storage & VMDK Operations**| ✅ `vdiskmanager` + raw parse | ✅ `vdiskmanager` via Bridge | ⚠️ Raw descriptor parse only | Optional for read, Req for create | User Read/Write | Disk creation, expansion, CID verified | `ERR_UNSUPPORTED_CAPABILITY: vdiskmanager` |
| **19** | **Diagnostics & Forensics** | ✅ `vmss2core`, logs, `.lck` | ✅ Proxied via Bridge | ⚠️ Statically inspects mounted logs | Optional | User Read | Lock analysis, panic trace verified | None for static logs |
| **20** | **Autonomous Workflows** | ✅ Full multi-step engine | ✅ Full multi-step engine | ⚠️ Degraded if steps need bridge | Optional | User / WHP | Automated provisioning & rollback | `ERR_UNSUPPORTED_CAPABILITY` on bridge steps |
| **21** | **Security & PathGuard** | ✅ Strict path containment | ✅ Strict path containment | ✅ Strict path containment | None | Security sandbox | Path traversal outside allowed roots blocked | Traversal raises `ERR_PATH_TRAVERSAL` |

---

## 3. Edge Case Validation Analysis

### Scenario A: VMware Workstation is Not Running
- **Condition**: The VMware Workstation GUI is closed, and no virtual machines are running (`vmware-vmx.exe` absent).
- **Native Windows Behavior**:
  - `vm_list` cleanly returns `{"running_vms": [], "total_running": 0}` alongside total registered VMs from `inventory.vmls`.
  - Window controller returns `None` when searching for VM window handles.
  - Headless power-on (`vm_power_on(headless=True)`) launches `vmrun.exe nogui` and powers on the VM without requiring the VMware GUI application to be open.
- **Docker Behavior**:
  - Exact parity: Routes lifecycle calls through the bridge; if the bridge is active, it starts the headless process.
  - Verified in `test_edge_case_vmware_not_running`.

### Scenario B: Windows Interactive Desktop is Locked
- **Condition**: The host workstation is locked (Workstation switch to `Winlogon` desktop via Win+L or inactivity lock).
- **Native Windows & Bridge Behavior**:
  - Windows API `OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)` detects that the input desktop is inaccessible (`ERROR_ACCESS_DENIED`).
  - Win32 coordinate injection (`gui_click`, `gui_send_key`, `gui_type_text`) is rejected with structured error:
    ```json
    {
      "code": "ERR_DESKTOP_LOCKED",
      "message": "Operation 'send_keys' rejected: The host interactive Windows desktop is locked or switched to Winlogon.",
      "remediation": "Unlock the Windows user desktop to enable Win32 input injection..."
    }
    ```
  - **Headless MKS Framebuffer Capture continues to succeed**: Direct MKS capture (`vmcli MKS captureScreenshot`) reads directly from the hypervisor's virtual display memory buffer without requiring the Windows Desktop Window Manager (DWM).
  - Verified in `test_edge_case_desktop_locked_rejects_input`.

### Scenario C: User is Logged Out / Windows Session 0 Isolation
- **Condition**: Process is executed inside Windows Session 0 (e.g. non-interactive Windows Service or SYSTEM daemon).
- **Behavior**:
  - `get_current_session_id()` detects `session_id == 0`.
  - Bridge immediately rejects GUI methods with `ERR_SESSION_ZERO_ISOLATION`.
  - Returns clear actionable remediation: *"The Windows Host Bridge must run as an interactive user-session process (Session 1+). Do not run the Host Bridge as a Windows background Service."*
  - Verified in `test_edge_case_session_zero_isolation`.

### Scenario D: Virtual Machine is Inaccessible or Path Security Boundary Violated
- **Condition**: VM path does not exist on disk, `.lck` holding directory is corrupted, or path traversal is attempted.
- **Behavior**:
  - Non-existent VMX: Resolves through `VMResolver` and returns structured `ERR_VM_NOT_FOUND` with list of known registered VMs.
  - Path Traversal attempt: `PathGuard` evaluates resolved path against `allowed_roots`; raises `ERR_PATH_TRAVERSAL` (`VMwareSecurityError`).
  - Stale `.lck` lock files: Diagnostics tool `diagnose_inspect_vm_folder` detects dead process holding lock and reports PID.
  - Verified in `test_edge_case_pathguard_security_violation`.

### Scenario E: Host Bridge Disconnection and Dynamic Recovery
- **Condition**: The Windows Host Bridge daemon stops or restarts while the Docker container is active.
- **Behavior**:
  - Initial request fails with structured `ERR_UNSUPPORTED_CAPABILITY` detailing the unreachable bridge endpoint and restart guidance.
  - The container's `RemoteHostBridgeClient` initiates an automatic retry with backoff.
  - Once the bridge restarts, the subsequent request automatically re-authenticates and succeeds without requiring a container restart or dropping container state.
  - Verified in `test_bridge_disconnection_and_dynamic_recovery`.

---

## 4. Architectural Conclusions

1. **Reference Implementation Supremacy**:
   - The **Native Windows** deployment remains the reference implementation with zero network hops, native Named Pipe IPC latency (<1ms), and direct Win32 API access.
2. **Container Parity via Secure Bridge**:
   - The **Docker deployment** achieves functional feature parity with Native Windows for all hypervisor, guest, storage, networking, and GUI automation tasks when paired with the authenticated Windows Host Bridge.
3. **Strict Security Posture**:
   - Simulated success is forbidden. Standalone containers without a host bridge cleanly degrade and explicitly report missing capabilities, ensuring AI agents never hallucinate success on unavailable operations.
