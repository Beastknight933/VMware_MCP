# CAPABILITY MATRIX: VMWARE DESKTOP HYPERVISORS
## Dual-Control, Cross-Platform & Dual-Deployment Hypervisor Operation Reference

This document provides an exhaustive, empirically verified capability matrix for every hypervisor, guest, hardware, networking, storage, and GUI operation across **Native Windows** (Workstation Pro 25H2), **Native Linux** (Workstation Pro 25H2 on Ubuntu, Debian, Fedora, RHEL, Arch/CachyOS), **Native macOS** (VMware Fusion 13.x/14.x on Apple Silicon and Intel), and **Docker** deployment architectures.

---

## 1. Classification Taxonomies

Every operation is classified by its primary underlying execution mechanism:

- **Class A**: Official REST API (`vmrest` / `vmrest.exe`, `VMRestManager` daemon)
- **Class B**: Official Command-Line Interface (`vmrun -T ws` on Windows/Linux, `vmrun -T fusion` on macOS, `vmcli`, `vmware-vdiskmanager`, `dictTool`, `vmss2core`, `mkisofs`)
- **Class C**: Configuration File Operation (Direct manipulation or via `dictTool` on `.vmx`, `inventory.vmls`, `vmInventory` (Fusion), `preferences.ini`, `vmnetnat.conf`/`nat.conf`, `vmnetdhcp.conf`)
- **Class D**: VMware Tools Guest Operation (In-guest execution requiring active `vmtoolsd` and authentication)
- **Class E**: Host OS Operation (Windows: Win32 Services, Registry, PowerShell NetAdapter; Linux: systemd units, `/proc`, loginctl, iproute2, Secret Service; macOS: `launchctl`, `sysctl`, BSD `ifconfig`, `ScreenSaverEngine`, Keychain)
- **Class F**: GUI Automation (Windows: Win32 Window API, DWM, SendInput, GDI; Linux: X11 xdotool/xclip/maim, Wayland ydotool/wtype/wl-clipboard/grim; macOS: AppleScript `osascript`, `cliclick`, `pbcopy`/`pbpaste`, `screencapture`)
- **Class G**: Unsupported / Enterprise ESXi only / Deprecated

---

## 2. Comprehensive Capability Matrix: Dual Control, Cross-Platform & Dual Deployment

| # | Operation Name | Class | MCP Tool Name(s) | Headless? | GUI? | Native? | Docker + Bridge? | Exact Hypervisor Interface | Verification Mechanism & Test Suite |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **I. INVENTORY & DISCOVERY** | | | | | | | | | |
| 1 | List Running VMs | B | `vm_list` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws list` | Subprocess output parsed; verified in `tests/test_vm_lifecycle_and_management.py` |
| 2 | Query Host Inventory | C / B | `vm_list`, `vm_get_info` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `inventory.vmls` / `dictTool.exe` | Parses `vmlist<N>.config`, tests existence; verified in `tests/test_inventory.py` |
| 3 | List Registered REST VMs | A | `vm_list` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `GET /vms` / `inventory.vmls` | Unified inventory parser; verified in `tests/test_tools.py` |
| 4 | Register VM in GUI | C / B | `vm_register` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `inventory_manager.register_vm` / `dictTool` | Confirmed index update in `inventory.vmls`; verified in `tests/test_inventory.py` |
| 5 | Register VM in REST | A | `vm_register` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | Unified registration | Verified in `tests/test_inventory.py` |
| 6 | Unregister VM | C / A | `vm_unregister` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `inventory_manager.unregister_vm` | Verified key prefix removal in `inventory.vmls`; tested in `tests/test_inventory.py` |
| **II. VM LIFECYCLE & POWER** | | | | | | | | | |
| 7 | Power On VM (Headless) | B | `vm_power_on` (`headless=True`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws start "<vmx>" nogui` | Pre-flight `.lck` check + polling `StateInspector`; verified in `tests/test_vm_lifecycle_and_management.py` |
| 8 | Power On VM (GUI) | B / F | `vm_power_on` (`headless=False`), `vm_open_gui` | ❌ No | ✅ Yes | ✅ Yes | ✅ Yes | `vmrun.exe -T ws start "<vmx>" gui` / `vmware.exe` | Window handle detection & process inspection; verified in `tests/test_gui_input.py` |
| 9 | Soft Graceful Shutdown | B / A | `vm_power_off` (`mode="soft"`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws stop "<vmx>" soft` | Polling `StateInspector` until `off`; verified in `tests/test_vm_lifecycle_and_management.py` |
| 10 | Hard Force Power Off | B / A | `vm_power_off` (`mode="hard"`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws stop "<vmx>" hard` | Verified state transitions to `off`; verified in `tests/test_vm_lifecycle_and_management.py` |
| 11 | Soft Graceful Reboot | B | `vm_restart` (`mode="soft"`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws reset "<vmx>" soft` | Verified execution and state inspection; verified in `tests/test_vm_lifecycle_and_management.py` |
| 12 | Hard Force Reset | B / A | `vm_restart` (`mode="hard"`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws reset "<vmx>" hard` | Verified reset execution; verified in `tests/test_vm_lifecycle_and_management.py` |
| 13 | Suspend VM (Save State) | B / A | `vm_suspend` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws suspend "<vmx>"` | Verified state transitions to `suspended`; verified in `tests/test_vm_lifecycle_and_management.py` |
| 14 | Pause VM Execution | B / A | `vm_pause` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws pause "<vmx>"` | Verified state transitions to `paused`; verified in `tests/test_vm_lifecycle_and_management.py` |
| 15 | Unpause VM Execution | B / A | `vm_unpause` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws unpause "<vmx>"` | Verified state transitions to `on`; verified in `tests/test_vm_lifecycle_and_management.py` |
| 16 | Delete Entire VM | B / A | `vm_delete` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun deleteVM` + directory rmtree | Confirmation token required + file absence check; verified in `tests/test_security.py` |
| **III. VM CREATION & CLONING** | | | | | | | | | |
| 17 | Create New VM | B | `vm_create` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmcli.exe VM Create` + `dictTool` | Hardware Version 22 validation + VMX creation; verified in `tests/test_e2e_integration.py` |
| 18 | Full Clone VM | B / A | `vm_clone` (`clone_type="full"`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws clone ... full` | Target VMX and VMDK existence verification; verified in `tests/test_vm_lifecycle_and_management.py` |
| 19 | Linked Clone VM | B | `vm_clone` (`clone_type="linked"`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws clone ... linked` | Target VMDK descriptor parent CID verification; verified in `tests/test_vm_lifecycle_and_management.py` |
| 20 | Create VM Template | B | `vm_clone` / VMX configuration | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | Read-only configuration packaging | Template file generation; verified in `tests/test_vm_lifecycle_and_management.py` |
| 21 | Deploy VM Template | B | `workflow_clone_and_reconfigure` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | Autonomous workflow template | Deploys and reconfigures hardware; verified in `tests/test_workflow.py` |
| **IV. HARDWARE CONFIGURATION & VMX** | | | | | | | | | |
| 22 | Query CPU/Memory Topology | B | `hw_get_cpu`, `hw_get_memory` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | VMX parsing + `dictTool query` | Validated topology bounds; verified in `tests/test_hw_compute.py` |
| 23 | Set vCPU Count | B / C | `hw_set_cpu` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set` + dry-run diff | Re-queried key verification; verified in `tests/test_hw_compute.py` |
| 24 | Set Cores Per Socket | B / C | `hw_set_cpu` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set` + divisibility check | Validates `numvcpus % cores == 0`; verified in `tests/test_hw_compute.py` |
| 25 | Set RAM / Memory Size | B / A / C | `hw_set_memory` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set memsize` | Minimum 4MB bound + dry-run preview; verified in `tests/test_hw_compute.py` |
| 26 | Set Arbitrary VMX Parameter | B / C | `vm_set_config_entry` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set` / `VMXConfigEngine` | Re-queried verification; verified in `tests/test_config_engine.py` |
| 27 | Query Arbitrary VMX Parameter | B / C | `vm_get_config` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe query` / `VMXParser` | Exact string extraction; verified in `tests/test_config_engine.py` |
| 28 | Enable / Disable 3D Acceleration | B / C | `hw_set_display` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set mks.enable3d` | Re-queried key verification; verified in `tests/test_hw_devices.py` |
| 29 | Configure Serial Named Pipe | B / C | `hw_configure_serial` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set serial0.*` | Pipe path syntax check; verified in `tests/test_hw_devices.py` |
| 30 | Enable Firmware (UEFI vs BIOS) | C / B | `hw_set_firmware` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set firmware` | Re-queried key verification; verified in `tests/test_hw_compute.py` |
| 31 | Enable Virtual TPM 2.0 | C / B | `hw_set_firmware` (`vtpm=True`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set vtpm.present` | Secure Boot dependency check; verified in `tests/test_hw_compute.py` |
| **V. VIRTUAL STORAGE & DISKS** | | | | | | | | | |
| 32 | Create New Virtual Disk (VMDK) | B | `storage_create_disk`, `hw_create_and_attach_disk` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmware-vdiskmanager.exe -c` | Disk descriptor existence & geometry check; verified in `tests/test_storage.py` |
| 33 | Expand Virtual Disk | B | `storage_expand_disk`, `hw_expand_disk` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmware-vdiskmanager.exe -x` | Capacity check after expansion; verified in `tests/test_storage.py` |
| 34 | Defragment Virtual Disk | B | `storage_check_disk` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmware-vdiskmanager.exe -d` | Subprocess exit code and output check; verified in `tests/test_storage.py` |
| 35 | Shrink Virtual Disk | B | `storage_convert_disk` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmware-vdiskmanager.exe -k` | Size verification; verified in `tests/test_storage.py` |
| 36 | Convert Virtual Disk Type | B | `storage_convert_disk` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmware-vdiskmanager.exe -r` | Destination disk created; verified in `tests/test_storage.py` |
| 37 | Check & Repair Sparse Disk | B | `storage_check_disk` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmware-vdiskmanager.exe -R` | Consistency report; verified in `tests/test_storage.py` |
| 38 | Check Disk Chain Consistency | B | `storage_validate_chain` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmware-vdiskmanager.exe -e` | Parent-CID chain validation; verified in `tests/test_storage.py` |
| 39 | Attach / Detach CD-ROM ISO | B / C | `hw_attach_iso`, `hw_eject_iso` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set sata0:1.fileName` | Device configuration verification; verified in `tests/test_hw_storage.py` |
| 40 | Add NVMe Controller & Port | B | `hw_set_controller` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set nvme0.present` | Controller presence re-query; verified in `tests/test_hw_storage.py` |
| **VI. SNAPSHOT MANAGEMENT** | | | | | | | | | |
| 41 | List Snapshots | B | `vm_snapshot_list` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws listSnapshots ... showTree` | Hierarchical tree parsed from stdout + `.vmsd`; verified in `tests/test_vmsd.py` |
| 42 | Create Snapshot | B | `vm_snapshot_create` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws snapshot` | Independent re-query confirming snapshot present; verified in `tests/test_e2e_integration.py` |
| 43 | Revert to Snapshot | B | `vm_snapshot_revert` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws revertToSnapshot` | Post-revert state inspection; verified in `tests/test_vm_lifecycle_and_management.py` |
| 44 | Delete Snapshot | B | `vm_snapshot_delete` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws deleteSnapshot` | Independent re-query confirming snapshot absent; verified in `tests/test_e2e_integration.py` |
| **VII. NETWORKING & DHCP** | | | | | | | | | |
| 45 | Discover Guest IP (Active) | B / A | `guest_get_ip_address` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun.exe -T ws getGuestIPAddress` | Returns validated IPv4 string; verified in `tests/test_guest_operations.py` |
| 46 | Discover Guest IP (Passive) | C / E | `guest_get_ip_address`, `net_list_dhcp_leases` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmnetdhcp.leases` + MAC lookup | Matches MAC without requiring VMware Tools; verified in `tests/test_network.py` |
| 47 | List Virtual Network Switches | A / B | `net_list_vmnets` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmnetdhcp.conf` + `vmnetnat.conf` + Windows adapters | Aggregates VMnet0, VMnet1, VMnet8; verified in `tests/test_network.py` |
| 48 | Add / Set Port Forwarding | A / B / C | `net_add_port_forwarding` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmnetnat.conf` parser & modifier | Confirms entry in NAT table; verified in `tests/test_network.py` |
| 49 | Remove Port Forwarding | A / B / C | `net_remove_port_forwarding` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmnetnat.conf` rule deletion | Confirms rule removal; verified in `tests/test_network.py` |
| 50 | Set Static DHCP Reservation | A / C | `net_list_dhcp_leases` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmnetdhcp.conf` parser | Confirms lease mapping; verified in `tests/test_network.py` |
| 51 | Restart Host Virtual Network | B / E | `net_troubleshoot`, `vmware_list_services` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | Windows Service Manager (`sc.exe`, `net.exe`) | Confirms `VMware NAT Service` Running; verified in `tests/test_services.py` |
| **VIII. GUEST OS OPERATIONS (VMWARE TOOLS)** | | | | | | | | | |
| 52 | Check Tools State | B / A | `guest_tools_status`, `guest_check_readiness` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun checkToolsState` | Returns structured readiness & version; verified in `tests/test_guest_readiness.py` |
| 53 | Run Executable in Guest | B / D | `guest_exec` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | Redirection wrapper via `vmrun runProgramInGuest` | Captures stdout, stderr, and exit code; verified in `tests/test_guest_operations.py` |
| 54 | Run Shell Script in Guest | B / D | `guest_exec_script` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `runScriptInGuest` / wrapper | Multiline execution with exit code; verified in `tests/test_guest_operations.py` |
| 55 | Copy File Host -> Guest | B / D | `guest_copy_to` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun CopyFileFromHostToGuest` | Transferred byte count & existence check; verified in `tests/test_e2e_integration.py` |
| 56 | Copy File Guest -> Host | B / D | `guest_copy_from` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun CopyFileFromGuestToHost` | Host file size & existence verified; verified in `tests/test_guest_operations.py` |
| 57 | Test File Exists in Guest | B / D | `guest_read_file`, `guest_list_directory` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun fileExistsInGuest` / listing | Returns file metadata or not found; verified in `tests/test_guest_operations.py` |
| 58 | List Processes in Guest | B / D | `guest_list_processes` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun listProcessesInGuest` | Structured PID, owner, cmdline table; verified in `tests/test_guest_operations.py` |
| 59 | Kill Process in Guest | B / D | `guest_kill_process` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun killProcessInGuest` | Subprocess exit code check; verified in `tests/test_guest_operations.py` |
| 60 | Manage Shared Folders (HGFS) | B / D | `hw_configure_shared_folder`, `hw_list_shared_folders` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun addSharedFolder` / VMX keys | Re-queried shared folder list; verified in `tests/test_hw_devices.py` |
| **IX. SCREEN CAPTURE & GUI INTERACTION** | | | | | | | | | |
| 61 | Capture Screen via MKS | B | `gui_capture_screenshot` (`backend="mks"`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmcli.exe MKS captureScreenshot` | PNG magic byte + dimension verification + base64; verified in `tests/test_gui_display.py` |
| 62 | Capture Screen via Tools | B / D | `gui_capture_screenshot` (`backend="tools"`) | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun captureScreen` | Image file verified; verified in `tests/test_gui_display.py` |
| 63 | Native VNC Framebuffer Access | C / F | `gui_configure_vnc` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | VMX VNC configuration (`remotedisplay.vnc.*`) | Re-queried VMX settings & port; verified in `tests/test_gui_display.py` |
| 64 | Send Keystrokes via MKS | B | `gui_send_key`, `gui_send_key_combination` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | Win32 Scancode injection / `vmrun` | Subprocess exit code + key sequence check; verified in `tests/test_gui_input.py` |
| 65 | Send Keystrokes via Tools | B / D | `gui_type_text` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmrun typeKeystrokesInGuest` | Subprocess execution check; verified in `tests/test_gui_input.py` |
| 66 | Win32 GUI Control | F | `gui_click`, `gui_move_mouse`, `gui_scroll` | ❌ No | ✅ Yes | ✅ Yes | ✅ Yes (Bridge) | Win32 `SendInput` / `mouse_event` | Window coordinate mapping; verified in `tests/test_gui_input.py` |
| **X. DIAGNOSTICS & FORENSICS** | | | | | | | | | |
| 67 | Convert Checkpoint to Core Dump | B | `diagnose_inspect_vm_folder` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `vmss2core.exe` capability detection | Detects memory checkpoint files; verified in `tests/test_diagnostics.py` |
| 68 | Inspect VM Lock Files (`.lck`) | C / E | `diagnose_inspect_vm_folder`, `vm_get_state` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | Filesystem scan + PID inspection | Identifies stale holding locks; verified in `tests/test_diagnostics.py` |
| 69 | Parse `vmware.log` | C / E | `diagnose_vm_logs`, `diagnose_full_vm_report` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | Text stream parser & regex engine | Identifies panics, WHP/ULM, and VIX errors; verified in `tests/test_diagnostics.py` |
| 70 | Query Hyper-V / WHP Status | E | `diagnose_host_virtualization`, `vmware_get_host_information` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | CIM / PowerShell diagnostic query | Detects WHP, HVCI, VBS; verified in `tests/test_diagnostics.py` |
| **XI. AUTOMATED PROVISIONING (MEDIA INJECTION)** | | | | | | | | | |
| 71 | Author Cloud-Init / Answer ISO | B | `install_generate_unattended_config` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `mkisofs.exe` execution | Generates cloud-init, Preseed, Kickstart, Windows XML; verified in `tests/test_storage.py` |
| 72 | Attach Answer ISO to VM | B / C | `install_automated_os`, `hw_attach_iso` | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes | `dictTool.exe set sata0:1.fileName` | CD-ROM attachment verification; verified in `tests/test_storage.py` |

---

## 3. High-Risk / Partially Supported Operations (Class G) & Documented Limitations

1. **Hot CPU / RAM Removal**:
   - *Status*: **Unsupported on Workstation Hosted Architecture**.
   - *Rationale*: VMware Workstation supports CPU and RAM Hot-Add when enabled in VMX (`vcpu.hotadd = "TRUE"`, `mem.hotadd = "TRUE"`), but Hot-Remove is an enterprise feature exclusive to ESXi and vSphere hypervisors.
   - *Behavior*: `hw_set_cpu` and `hw_set_memory` allow reducing resources only while the VM is powered off.

2. **Key-less vTPM on Workstation 25H2**:
   - *Status*: **Requires VM Encryption or Experimental Parameter Set**.
   - *Rationale*: Standard vTPM on Workstation 25H2 requires VM configuration encryption with a password. Modifying TPM configurations without matching NVRAM state renders Windows 11 BitLocker unbootable.
   - *Behavior*: `hw_set_firmware` configures `vtpm.present` and verifies matching EFI firmware.

3. **Win32 Interactive Desktop Automation Without Host Bridge**:
   - *Status*: **Unsupported in Disconnected Container Environments**.
   - *Rationale*: Win32 GUI automation (`gui_click`, `gui_move_mouse`, `PrintWindow`) operates against the Windows Desktop Window Manager (DWM). When running in a standalone Docker container without an active, paired Windows Host Bridge in an interactive user desktop session, Win32 coordinate injection cannot access the host desktop.
   - *Behavior*: The server detects the absence of the Host Bridge and returns structured `ERR_UNSUPPORTED_CAPABILITY` detailing that the Windows Host Bridge daemon must be launched in an interactive user session. It never simulates success.

4. **Interactive Desktop Locked State**:
   - *Status*: **Win32 GUI Input Rejected; Headless MKS Capture Operational**.
   - *Rationale*: When the host desktop is locked (e.g. Win+L or lock screen), Windows switches the active desktop from `Default` to `Winlogon`. `OpenInputDesktop` fails, preventing Win32 `SendInput` coordinate injection.
   - *Behavior*: The server detects the locked desktop state and raises structured `ERR_DESKTOP_LOCKED` for keyboard and mouse injection. Headless MKS screen capture (`vmcli MKS captureScreenshot`) operates directly against the hypervisor virtual display buffer and continues to function without DWM.

5. **Windows Session 0 Isolation**:
   - *Status*: **Strictly Rejected for GUI Automation**.
   - *Rationale*: Windows Vista+ isolates non-interactive background services in Session 0 with no desktop or window access.
   - *Behavior*: The bridge detects `session_id == 0` via `ProcessIdToSessionId` and raises structured `ERR_SESSION_ZERO_ISOLATION` with explicit remediation instructions.

6. **Apple Silicon (ARM64) Virtualization Boundary**:
   - *Status*: **Cross-ISA Virtualization Blocked (x86/x86_64 Guests on ARM64 Hosts)**.
   - *Rationale*: Apple Silicon (M1/M2/M3/M4) relies on Apple's `Hypervisor.framework`, which provides type-2 hypervisor capabilities for ARM64 only. It does not provide dynamic binary translation (such as Rosetta) for virtual machine kernels. Attempting to power on an x86 or x86_64 guest on an Apple Silicon host causes immediate hypervisor panic or silent crash.
   - *Behavior*: `ArchitectureValidator` intercepts VM power-on and creation operations before execution. If an x86 VM is targeted on an ARM64 host, it raises structured `ERR_ARCHITECTURE_INCOMPATIBLE` (`VMwareArchitectureIncompatibleError`) with explicit remediation guidance.

7. **macOS TCC Privacy Permissions (Accessibility & Screen Recording)**:
   - *Status*: **Enforced by macOS Transparency, Consent, and Control (TCC)**.
   - *Rationale*: Synthetic keyboard/mouse injection via AppleScript requires Accessibility permission (`AXIsProcessTrusted`). Display and window capture via `screencapture` requires Screen Recording permission (`CGPreflightScreenCaptureAccess`).
   - *Behavior*: `MacOSGUIController` executes non-blocking pre-flight privacy checks before attempting GUI automation. If permissions are missing, it raises structured `ERR_MACOS_PERMISSION_DENIED` (`VMwareMacOSPermissionError`) specifying the exact toggle in macOS System Settings > Privacy & Security.

---

## 4. Linux Platform Operational Reference (Workstation Pro 25H2+)

The Linux backend operates natively against Linux Workstation Pro 25H2+ installations.

| Subsystem | Linux Mechanism | Fallback / Alternative | Headless Support |
| :--- | :--- | :--- | :--- |
| **CLI & Automation** | `/usr/bin/vmrun -T ws`, `/usr/lib/vmware/bin/dictTool` | `shutil.which` PATH discovery | ✅ Yes |
| **Virtual Disks** | `/usr/bin/vmware-vdiskmanager` | Native VMDK geometry inspection | ✅ Yes |
| **REST Daemon** | `/usr/bin/vmrest` (port 8697) | `VMRestManager` daemon controller | ✅ Yes |
| **Services & Init** | `systemctl is-active <unit>` | `/etc/init.d/vmware status` | ✅ Yes |
| **Networking** | `ip -json addr show`, `/etc/vmware/networking` | `/sys/class/net/vmnet*` | ✅ Yes |
| **DHCP / NAT** | `/etc/vmware/vmnetdhcp.conf`, `/etc/vmware/vmnet8/nat/nat.conf` | Candidate leases scan | ✅ Yes |
| **Credentials** | Secret Service (`secret-tool` / `keyring`) | `/etc/machine-id` Fernet vault | ✅ Yes |
| **X11 GUI** | `xdotool`, `xclip`, `maim`, `wmctrl` | X11 root window tree traversal | ❌ Requires X11 session |
| **Wayland GUI** | `ydotool` (`/dev/uinput`), `wl-clipboard`, `grim` | KDE KWin D-Bus, GNOME Shell | ❌ Requires Wayland session |
| **MKS Framebuffer** | `vmcli MKS captureScreenshot` | In-guest `vmrun captureScreen` | ✅ Fully Headless (BIOS/OS) |

---

## 5. macOS & VMware Fusion Operational Reference (Fusion 13.x, 14.x & Tech Preview)

The macOS backend operates natively against VMware Fusion installations on Apple Silicon (`arm64`) and Intel (`x86_64`) hosts.

| Subsystem | macOS Mechanism | Fallback / Alternative | Headless Support |
| :--- | :--- | :--- | :--- |
| **CLI & Automation** | `/Applications/VMware Fusion.app/Contents/Public/vmrun -T fusion` | Custom bundle installation paths | ✅ Yes |
| **Virtual Disks** | `Contents/Library/vmware-vdiskmanager` | Native VMDK geometry inspection | ✅ Yes |
| **REST Daemon** | `Contents/Library/vmrest` (port 8697) | `VMRestManager` daemon controller | ✅ Yes |
| **Virtual Network Tools**| `Contents/Library/vnetlib` | BSD `ifconfig` parser | ✅ Yes |
| **VM Packages / Bundles**| `.vmwarevm` package resolution to contained `.vmx` | Direct `.vmx` path lookup | ✅ Yes |
| **Inventory** | `~/Library/Application Support/VMware Fusion/vmInventory` | Standard directory scan | ✅ Yes |
| **Services & Init** | `launchctl list` (`com.vmware.*`) | Process table matching (`pgrep`) | ✅ Yes |
| **Host Networking** | BSD `ifconfig` parsing (inet, broadcast, status) | Native interface enumerator | ✅ Yes |
| **DHCP / NAT Config** | `/Library/Preferences/VMware Fusion/vmnet-dhcpd-vmnet8.leases`, `vmnet8/nat.conf` | Standard Fusion preference dirs | ✅ Yes |
| **Credentials** | macOS Keychain (`security find-generic-password`) | Encrypted Fernet fallback | ✅ Yes |
| **Aqua GUI Windows** | AppleScript (`osascript`) window name & index querying | Carbon / Cocoa window matching | ❌ Requires Aqua session |
| **Aqua GUI Input** | AppleScript keystrokes & `cliclick` coordinate clicks | Window focus & keystroke queue | ❌ Requires Accessibility (TCC) |
| **Aqua GUI Capture** | `screencapture -x -l <wid>` / region grab | Cocoa display stream | ❌ Requires Screen Recording (TCC) |
| **MKS Framebuffer** | `vmcli MKS captureScreenshot` | In-guest `vmrun captureScreen` | ✅ Fully Headless (BIOS/OS) |

### Architecture Compatibility Matrix: Apple Silicon vs Intel

| Host CPU Architecture | Guest OS Architecture | Allowed by MCP? | Result / Error Code |
| :--- | :--- | :--- | :--- |
| **Apple Silicon (`arm64`)** | ARM64 (`arm64`, `aarch64`) | ✅ **YES** | Native hardware-assisted execution |
| **Apple Silicon (`arm64`)** | x86 / x86_64 (`i386`, `amd64`) | ❌ **NO** | Blocked with `ERR_ARCHITECTURE_INCOMPATIBLE` |
| **Intel macOS (`x86_64`)** | x86 / x86_64 (`i386`, `amd64`) | ✅ **YES** | Native VT-x hardware-assisted execution |
| **Intel macOS (`x86_64`)** | ARM64 (`arm64`, `aarch64`) | ❌ **NO** | Blocked with `ERR_ARCHITECTURE_INCOMPATIBLE` |

---

## 6. Distribution, Packaging & Multi-Client Parity (Phase 15)

The server provides a unified, cross-platform distribution framework ensuring zero difference in AI agent implementations across Windows, Linux, and macOS:

### Multi-Client Parity Matrix

| AI Agent Client | Standard Config Location | Transport | Windows | Linux | macOS | Docker |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Google Antigravity** | `~/.antigravity/mcp_config.json` | stdio / HTTP | ✅ Native | ✅ Native | ✅ Native | ✅ HTTP/SSE |
| **OpenAI Codex** | `~/.codex/config.json` | stdio / HTTP | ✅ Native | ✅ Native | ✅ Native | ✅ HTTP/SSE |
| **Claude Code & Desktop** | AppData / ~/.config / Application Support | stdio / HTTP | ✅ Native | ✅ Native | ✅ Native | ✅ HTTP/SSE |
| **Generic MCP Clients** | Any JSON-RPC 2.0 Client | stdio / HTTP | ✅ Native | ✅ Native | ✅ Native | ✅ HTTP/SSE |

### Distribution & Service Integration

| Subsystem | Windows Mechanism | Linux Mechanism | macOS Mechanism | Non-Elevated Guarantee |
| :--- | :--- | :--- | :--- | :--- |
| **Automated Installer** | `scripts/install_windows.ps1` | `scripts/install_linux.sh` | `scripts/install_macos.sh` | ✅ Installs into user context |
| **User Background Service**| User Startup Batch / Task | `systemd --user` unit | `LaunchAgent` plist | ✅ Runs in user session (not root/Session 0) |
| **Desktop Launcher** | Start Menu Shortcut | XDG `.desktop` launcher | Application bundle / Terminal | ✅ User menu integration |
| **Pre-Flight Diagnostics** | `vmware-mcp doctor` | `vmware-mcp doctor` | `vmware-mcp doctor` | ✅ Unified health report |
| **Config Generation** | `vmware-mcp config-client` | `vmware-mcp config-client` | `vmware-mcp config-client` | ✅ Safe JSON merging |
| **Clean Uninstaller** | `scripts/uninstall_windows.ps1` | `scripts/uninstall_linux.sh` | `scripts/uninstall_macos.sh` | ✅ Complete cleanup |
