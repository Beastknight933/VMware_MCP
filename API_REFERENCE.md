# UNIVERSAL VMWARE WORKSTATION MCP: COMPLETE API REFERENCE

This document provides the formal Model Context Protocol (MCP) tool specifications for the **Universal VMware Workstation MCP Server** across Phases 1, 2, 3, 4, 5, 6, and 7. All tools accept structured JSON arguments and return verified JSON payloads.

---

## 1. Summary of Exposed Tools (131 Tools Total)

### Foundational Discovery & Diagnostics (Phase 1 - 7 Tools)
1. `vmware_detect_installation`: Detects installation paths, product codes, registry keys, and available binary executables.
2. `vmware_get_version`: Returns hypervisor version (`25.0.1`), build number (`25219725`), and release series (`25H2`).
3. `vmware_list_services`: Queries live execution state of Windows VMware daemons (`VMAuthdService`, `VMnetDHCP`, `VMware NAT Service`, etc.).
4. `vmware_get_capabilities`: Reports hypervisor automation capabilities (`dictTool`, `vmcli`, `vmrun`, `vdiskmanager`, etc.).
5. `vmware_health`: Comprehensive diagnostic check of installation health, service status, and WHP coexistence.
6. `vmware_get_host_information`: Queries Windows host architecture, OS build, Hyper-V status, and active running VMs.
7. `vmware_get_diagnostics`: Returns deep diagnostics, audit log size, and host optimization recommendations.

### Virtual Machine Inventory & Configuration (Phase 2 - 6 Tools)
8. `vm_list`: Enumerates all virtual machines on the host (combining running processes, GUI library, and disk folders).
9. `vm_get_info`: Retrieves full hardware topology (vCPU, RAM, NICs, Disks, firmware, guest OS, tools status).
10. `vm_get_state`: Inspects real-time power state, active lock files (`.lck`), locking PIDs, and encryption flags.
11. `vm_get_config`: Queries specific keys or extracts sanitized configuration parameters from the `.vmx` dictionary.
12. `vm_register`: Registers an existing `.vmx` virtual machine into the VMware Workstation GUI library (`inventory.vmls`).
13. `vm_unregister`: Removes a VM from the GUI library without deleting virtual disk files.

### Virtual Machine Provisioning & Lifecycle (Phase 2 - 12 Tools)
14. `vm_create`: Provisions a new VM with Hardware Version 22, vCPUs, RAM, storage, and guest OS type.
15. `vm_clone`: Clones an existing VM (supporting both full copies and linked snapshot-based clones).
16. `vm_delete`: Permanently deletes VM files with safety confirmation tokens and automatic inventory cleanup.
17. `vm_power_on`: Powers on a virtual machine headlessly (background) or in the visible GUI window.
18. `vm_power_off`: Powers off a virtual machine with graceful soft shutdown or forced immediate cut.
19. `vm_restart`: Reboots a virtual machine ('soft' graceful restart or 'hard' power reset).
20. `vm_suspend`: Suspends VM execution and saves memory state to a checkpoint file (`.vmss`).
21. `vm_resume`: Resumes execution of a suspended virtual machine.
22. `vm_pause`: Freezes virtual CPU clocks in memory without writing to disk.
23. `vm_unpause`: Resumes virtual CPU clocks for a paused virtual machine.
24. `vm_open_gui`: Launches the VMware Workstation desktop GUI application displaying target VM.
25. `vm_close_gui`: Requests closure of the VM tab in the VMware Workstation GUI.

### Snapshot Management (Phase 2 - 5 Tools)
26. `vm_snapshot_list`: Lists all snapshots for a VM, including tree hierarchy, descriptions, and timestamps.
27. `vm_snapshot_create`: Creates a point-in-time snapshot with name and optional description.
28. `vm_snapshot_revert`: Reverts VM state to a designated snapshot.
29. `vm_snapshot_delete`: Deletes a snapshot and merges delta storage (with optional recursive child deletion).
30. `vm_snapshot_rename`: Updates snapshot display name and description in `.vmsd` without altering disk data.

### Virtual Hardware: Compute, Memory & Firmware (Phase 3 - 8 Tools)
31. `hw_get_cpu`: Inspects virtual CPU count, cores per socket, socket allocation, hot-add, and nested virtualization settings.
32. `hw_set_cpu`: Configures virtual CPU count, cores per socket, hot-add, Intel VT-x/AMD-V nested virtualization, and vPMC.
33. `hw_get_memory`: Inspects virtual RAM capacity in MB and GB, and memory hot-add setting.
34. `hw_set_memory`: Configures virtual RAM allocation in Megabytes (MB) and memory hot-add.
35. `hw_get_firmware`: Inspects boot firmware architecture (BIOS or UEFI), Secure Boot status, and virtual TPM.
36. `hw_set_firmware`: Configures boot firmware (BIOS or UEFI), UEFI Secure Boot, and virtual TPM (vTPM).
37. `hw_get_compatibility`: Inspects virtual hardware compatibility version, guest OS identifier, and VM display name.
38. `hw_set_compatibility`: Configures virtual hardware version (e.g. 21, 22), guest OS type, and display name.

### Virtual Hardware: Storage Controllers, Disks & Media (Phase 3 - 11 Tools)
39. `hw_list_controllers`: Lists all virtual storage controllers (SCSI, SATA, NVMe, IDE) configured in the VM.
40. `hw_set_controller`: Configures or adds a storage controller (enable NVMe, change SCSI model to pvscsi/lsilogic).
41. `hw_list_disks`: Inspects and lists all attached virtual hard disks, their bus nodes (e.g. `scsi0:0`), and sizes.
42. `hw_attach_disk`: Attaches an existing VMDK virtual disk to a specified storage node (e.g. `scsi0:0`, `nvme0:0`, `sata0:0`).
43. `hw_detach_disk`: Detaches a virtual disk from a storage node (does not delete the underlying VMDK file).
44. `hw_create_and_attach_disk`: Creates a new virtual disk file via `vmware-vdiskmanager` and attaches it to the VM.
45. `hw_expand_disk`: Expands an existing virtual disk (`.vmdk`) to a larger capacity using `vmware-vdiskmanager`.
46. `hw_list_optical_drives`: Inspects and lists all CD/DVD optical drives in the VM and mounted ISO media.
47. `hw_attach_iso`: Mounts an ISO disk image to an optical CD/DVD drive (e.g. `sata0:1`, `ide1:0`).
48. `hw_eject_iso`: Ejects an ISO disk image from a virtual CD/DVD drive.
49. `hw_configure_floppy`: Configures or attaches a virtual floppy disk drive and `.flp` disk image.

### Virtual Hardware: Virtual Network Adapters (Phase 3 - 3 Tools)
50. `hw_list_network_adapters`: Inspects and lists all virtual network adapters (`ethernet0`-`9`), network modes, and MAC addresses.
51. `hw_set_network_adapter`: Configures or adds a virtual network adapter (NAT, Bridged, Host-Only, Custom VMnet, `vmxnet3`/`e1000e`, static/generated MAC).
52. `hw_remove_network_adapter`: Disables and removes a virtual network adapter from the virtual machine.

### Virtual Hardware: Display, Peripherals & VMX Mutation (Phase 3 - 11 Tools)
53. `hw_get_display`: Inspects virtual display adapter, 3D hardware acceleration status, VRAM size, and monitor count.
54. `hw_set_display`: Configures virtual display parameters, 3D graphics acceleration, and video RAM (VRAM) allocation.
55. `hw_configure_usb`: Configures virtual USB controller architecture (USB 1.1, USB 2.0, USB 3.0, USB 3.1 xHCI).
56. `hw_configure_sound`: Configures virtual audio card (e.g. High Definition Audio `hdaudio` or `es1371`).
57. `hw_configure_serial`: Configures a virtual serial (COM) port connected to a named pipe, file, or physical port.
58. `hw_configure_parallel`: Configures a virtual parallel (LPT) port.
59. `hw_list_shared_folders`: Inspects and lists all Host-Guest Shared Folders (HGFS) configured for the virtual machine.
60. `hw_configure_shared_folder`: Configures or mounts a Host-Guest Shared Folder (HGFS) offline and at runtime via `vmrun`.
61. `hw_remove_shared_folder`: Removes a Host-Guest Shared Folder (HGFS) from the virtual machine.
62. `vm_set_config_entry`: Safely sets or updates an arbitrary VMX key using `dictTool` with backup, validation, and verification.
63. `vm_remove_config_entry`: Safely removes an arbitrary configuration key from the VMX file using `dictTool`.

### In-Guest Operating System Automation (Phase 4 - 25 Tools)
64. `guest_check_readiness`: Evaluates VMware Tools state, IP reachability, SSH, WinRM, and diagnoses missing prerequisites.
65. `guest_set_credential`: Stores encrypted guest OS credentials in the isolated credential vault (never outputs secrets).
66. `guest_list_credentials`: Lists stored guest credential profiles with passwords safely redacted.
67. `guest_remove_credential`: Removes a stored guest credential profile from the vault.
68. `guest_exec`: Executes an arbitrary command in a Linux or Windows guest with working directory, stdout, stderr, and exit code.
69. `guest_exec_script`: Executes an arbitrary multi-line script (bash, sh, PowerShell, or batch) in the guest OS.
70. `guest_start_process`: Starts an asynchronous background command in the guest and returns an operation polling job ID.
71. `guest_poll_process`: Polls status, exit code, stdout, and stderr of an asynchronous background job.
72. `guest_list_processes`: Lists running processes inside the guest with PIDs, owners, and command lines.
73. `guest_kill_process`: Terminates an in-guest process by PID.
74. `guest_get_os_info`: Inspects guest operating system distribution, kernel, architecture, and hostname.
75. `guest_get_ip_address`: Retrieves guest IP address via VMware Tools or passive DHCP lease correlation.
76. `guest_get_disk_usage`: Inspects in-guest partition capacity, mount points, and available disk space.
77. `guest_list_users`: Inspects user accounts inside the guest OS.
78. `guest_list_services`: Inspects active system services (systemd / Windows Services) in the guest OS.
79. `guest_copy_to`: Transfers a file from the host filesystem into the guest virtual machine filesystem.
80. `guest_copy_from`: Transfers a file from the guest virtual machine filesystem to the host filesystem.
81. `guest_read_file`: Reads text content of a file inside the guest filesystem.
82. `guest_write_file`: Creates or updates text files inside the guest filesystem.
83. `guest_list_directory`: Lists directory contents inside the guest filesystem.
84. `guest_create_directory`: Creates a directory inside the guest filesystem.
85. `guest_delete_file`: Deletes a file inside the guest filesystem.
86. `guest_delete_directory`: Deletes a directory inside the guest filesystem.
87. `guest_tools_status`: Inspects VMware Tools execution status (`running`, `installed`, `uninstalled`).
88. `guest_tools_install`: Mounts the VMware Tools installation ISO image in the guest virtual optical drive.

### GUI, Display & Input Automation (Phase 5 - 14 Tools)
89. `gui_capture_screenshot`: Captures the current virtual machine display frame buffer as a PNG image with multimodal base64 content for agent vision.
90. `gui_get_display_state`: Inspects current display parameters, open VMware Workstation GUI window handles, VNC configuration, and capture backends.
91. `gui_send_key`: Sends an individual keyboard key press to the virtual machine (works at BIOS/UEFI, GRUB, and OS boot).
92. `gui_send_key_combination`: Sends a key combination (e.g. `['ctrl', 'alt', 'del']`, `['alt', 'f4']`) to the VM.
93. `gui_type_text`: Types a sequence of characters or text directly into the virtual machine display.
94. `gui_move_mouse`: Moves the mouse pointer to `(x, y)` coordinates within the VMware Workstation VM viewport.
95. `gui_click`: Clicks the mouse (`left`, `right`, or `middle`) at specified `(x, y)` coordinates within the VM viewport.
96. `gui_double_click`: Double-clicks the left mouse button at `(x, y)` coordinates within the VM viewport.
97. `gui_scroll`: Scrolls the mouse wheel at `(x, y)` coordinates (positive delta = up, negative = down).
98. `gui_set_resolution`: Sets the virtual display resolution for the virtual machine (e.g. 1920x1080, 1280x720).
99. `gui_set_window_mode`: Toggles VMware Workstation between `fullscreen` and `windowed` display modes.
100. `gui_get_clipboard`: Reads current text content from the clipboard (synchronized with the guest VM via VMware Tools).
101. `gui_set_clipboard`: Places text onto the clipboard for pasting into the virtual machine.
102. `gui_configure_vnc`: Enables or configures VMware Workstation's native headless VNC server in the VMX for direct RFB protocol access.

### Virtual Networking Management (Phase 6 - 8 Tools)
103. `net_list_vmnets`: Discovers all VMware virtual networks (VMnet0 to VMnet19), topologies (bridged, host_only, nat), subnets, DHCP settings, and host adapters.
104. `net_list_dhcp_leases`: Query active and recorded DHCP leases from the VMware DHCP server (VMnetDHCP), correlating IPs, MACs, and client hostnames.
105. `net_list_port_forwarding`: Inspect inbound NAT port forwarding rules configured in `vmnetnat.conf` (mapping host ports to guest VM IP:port).
106. `net_add_port_forwarding`: Add a TCP or UDP inbound port forwarding rule to VMware NAT (`vmnetnat.conf`).
107. `net_remove_port_forwarding`: Remove an inbound NAT port forwarding rule from `vmnetnat.conf` by protocol and host port.
108. `net_test_connectivity`: Test network reachability from host to target IP via ICMP echo ping and TCP service port probing.
109. `net_test_vm_connectivity`: Resolve a virtual machine's MAC address from its VMX, look up its assigned IP, and run reachability tests.
110. `net_troubleshoot`: Run deep diagnostic analysis across VMware networking services, host adapters, DHCP status, and NAT configuration.

### Storage & VMDK Chain Management (Phase 6 - 9 Tools)
111. `storage_discover_disks`: Scan a folder for VMware Virtual Disks (`.vmdk`), parsing capacities, formats, and filtering extent slices.
112. `storage_inspect_vmdk`: Inspect complete VMDK descriptor details (CID, parentCID, extents, storage format, capacity, geometry, and adapter type).
113. `storage_create_disk`: Create a new virtual disk (`.vmdk`) using `vmware-vdiskmanager` (supports growable, split, and preallocated formats).
114. `storage_expand_disk`: Expand an existing virtual disk (`.vmdk`) to a larger capacity with snapshot dependency safety validation.
115. `storage_convert_disk`: Convert virtual disk storage format (e.g. split sparse to monolithic, or thin to preallocated) via `vmware-vdiskmanager`.
116. `storage_check_disk`: Execute consistency and chain validation checks on a virtual disk using `vmware-vdiskmanager -R` and `-e`.
117. `storage_validate_chain`: Inspect and validate a snapshot delta disk dependency chain (verifying CID -> parentCID linkages and detecting broken links).
118. `storage_discover_isos`: Search common host folders for ISO images and correlate which virtual machines currently mount each image.
119. `storage_inspect_iso`: Inspect an ISO image file's validity, size in MB/GB, and check ISO 9660 volume descriptors.

### Automated OS Installation (Phase 6 - 2 Tools)
120. `install_automated_os`: Execute end-to-end unattended virtual machine installation pipeline (provisions VM, synthesizes unattended floppy, attaches ISO, and boots).
121. `install_generate_unattended_config`: Generate distribution-specific unattended installation files (`autounattend.xml`, `preseed.cfg`, `ks.cfg`, or cloud-init `user-data`).

### Autonomous Workflow Engine (Phase 7 - 5 Tools)
122. `workflow_clone_and_reconfigure`: Clones an existing virtual machine and applies virtual hardware reconfigurations with postcondition validation.
123. `workflow_run_in_guest_and_collect`: Ensures VM is powered on, runs in-guest command, and transfers resulting artifact back to host.
124. `workflow_safe_guest_mutate`: Creates a safety snapshot prior to in-guest mutation, executes command, and automatically rolls back if execution fails.
125. `workflow_install_guest_software`: Detects guest OS package manager (apt, dnf, pacman, winget) and installs packages with automated snapshot protection.
126. `workflow_recover_failed_install`: Diagnoses and cleans up interrupted installations, removing stale lock directories and resetting optical/floppy media.

### Deep Diagnostics & System Auditing (Phase 7 - 5 Tools)
127. `diagnose_vm_logs`: Parses and analyzes `vmware.log` / `mksSandbox.log` for PANIC, ERROR, WARNING, WHP/Hyper-V coexistence, and generates remediations.
128. `diagnose_inspect_vm_folder`: Explains every file in a VM directory, categorizes roles (.vmx, .vmdk, .nvram, .vmsd, .lck), computes disk footprint, and detects stale locks.
129. `diagnose_full_vm_report`: Produces consolidated multi-subsystem diagnostic audit synthesizing VMX, hardware, disk chains, folder inspection, networking, and log findings into a unified health rating (HEALTHY, DEGRADED, CRITICAL).
130. `diagnose_vm_network`: Diagnoses VM network reachability issues (adapter disconnected at boot, VMnetDHCP / NAT service status, DHCP IP lease mapping).
131. `diagnose_host_virtualization`: Audits host platform virtualization readiness, WHP coexistence, VMware services, and disk free space on VM storage volumes.

---

## 2. In-Guest Operation Architecture

### A. Isolated Credential Vault
- Hypervisor credentials and guest OS accounts are strictly separated.
- Passwords are encrypted at rest using AES-128-CBC / HMAC-SHA256 (via Fernet).
- Profile lookups resolve automatically by VM name or VMX path binding.
- Logs and tool returns redact all passwords and private key data.

### B. Multi-Backend In-Guest Routing
Operations route dynamically based on availability:
1. **VMware Tools (`vmrun`)**: Direct hypervisor channel operating without requiring open network ports or firewalls.
   - Command output capture using atomic redirection wrappers (`/tmp/mcp_out_*.txt` / `%TEMP%\mcp_out_*.txt`).
   - Asynchronous job execution with `-noWait` and marker polling.
2. **SSH (`paramiko`)**: Network-level channel for Linux/Windows guests over port 22.
3. **WinRM (`PowerShell Remoting`)**: Native remoting channel for Windows guests over port 5985.

---

## 3. Tool Details: In-Guest Execution

### `guest_check_readiness`
Evaluates full in-guest readiness.
- **Parameters**:
  - `identifier` (string, required): VM display name, UUID, or `.vmx` path.
- **Response**:
  ```json
  {
    "vmx_path": "C:\\Virtual Machines\\CachyOS\\CachyOS.vmx",
    "display_name": "CachyOS",
    "power_state": "on",
    "tools_installed": true,
    "tools_running": true,
    "tools_status": "running",
    "ip_address": "192.168.126.130",
    "ssh_available": true,
    "winrm_available": false,
    "available_backends": ["tools", "ssh"],
    "recommended_backend": "tools",
    "is_ready_for_interaction": true,
    "missing_prerequisites": [],
    "remediation_steps": []
  }
  ```

---

### `guest_exec`
Executes an arbitrary command inside a guest OS with stdout, stderr, and exit code capture.
- **Parameters**:
  - `identifier` (string, required): VM identifier.
  - `command` (string, required): Executable or shell command.
  - `args` (list of strings, optional): Command arguments.
  - `working_dir` (string, optional): Working directory inside guest.
  - `profile_name` (string, optional): Stored credential profile.
  - `username` (string, optional): Ad-hoc username.
  - `password` (string, optional): Ad-hoc password.
  - `backend` (string, optional, default: `"auto"`): `"auto"`, `"tools"`, `"ssh"`, `"winrm"`.
  - `timeout_sec` (float, optional, default: `60.0`): Execution timeout.
- **Response**:
  ```json
  {
    "success": true,
    "exit_code": 0,
    "stdout": "Linux cachyos-vm 6.13.0-cachyos x86_64\n",
    "stderr": "",
    "duration_ms": 312.4,
    "command": "uname -a",
    "backend": "tools"
  }
  ```

---

### `guest_start_process` & `guest_poll_process`
Asynchronous process launch and status polling.
- **Parameters (`guest_start_process`)**:
  - `identifier` (string, required): VM identifier.
  - `command` (string, required): Long-running command.
- **Response (`guest_start_process`)**:
  ```json
  {
    "job_id": "job_a1b2c3d4",
    "status": "started",
    "command": "apt-get update"
  }
  ```
- **Parameters (`guest_poll_process`)**:
  - `job_id` (string, required): Job identifier.
- **Response (`guest_poll_process` when completed)**:
  ```json
  {
    "job_id": "job_a1b2c3d4",
    "status": "completed",
    "exit_code": 0,
    "stdout": "Hit:1 http://archive.ubuntu.com/ubuntu ...",
    "stderr": "",
    "success": true
  }
  ```

---

### `guest_copy_to` & `guest_copy_from`
Bidirectional host-to-guest file transfer.
- **Parameters (`guest_copy_to`)**:
  - `identifier` (string, required): VM identifier.
  - `host_path` (string, required): Path on host filesystem.
  - `guest_path` (string, required): Path on guest filesystem.

---

## 4. GUI & Display Automation Architecture (Phase 5)

### A. Headless MKS vs. GUI Console Window Requirements

| Operation | Tool | Headless Mode (No Desktop Window) | GUI Window Required (`vmware.exe`) | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Framebuffer Capture** | `gui_capture_screenshot` | ✅ Yes | ❌ No | Uses `vmcli MKS captureScreenshot`; functions at BIOS/UEFI, GRUB, OS installer, and login screens. |
| **Display State** | `gui_get_display_state` | ✅ Yes | ❌ No | Queries running state, VNC port, and detects open window handles if present. |
| **Virtual Keyboard** | `gui_send_key` | ✅ Yes | ❌ No | Injects USB HID scancodes via hypervisor virtual keyboard controller (`vmcli MKS sendKeyEvent`). |
| **Key Combination** | `gui_send_key_combination` | ✅ Yes | ❌ No | Computes modifier bitmasks (`ctrl`, `shift`, `alt`, `gui`) and dispatches via MKS. |
| **Text Keystrokes** | `gui_type_text` | ✅ Yes | ❌ No | Uses `vmcli MKS sendKeySequence`; falls back to `vmrun typeKeystrokesInGuest`. |
| **Guest Resolution** | `gui_set_resolution` | ✅ Yes | ❌ No | Direct hypervisor resolution control via `vmcli MKS SetGuestResolution <w> <h>`. |
| **VNC RFB Setup** | `gui_configure_vnc` | ✅ Yes | ❌ No | Configures atomic `RemoteDisplay.vnc.*` parameters in VMX for headless RFB clients. |
| **Mouse Motion** | `gui_move_mouse` | ❌ No | ✅ Yes | Directs Win32 `WM_MOUSEMOVE` to the embedded `MKSEmbedded` viewport HWND. |
| **Mouse Clicking** | `gui_click`, `gui_double_click` | ❌ No | ✅ Yes | Dispatches `WM_LBUTTONDOWN`/`WM_LBUTTONUP` with client coordinate validation. |
| **Mouse Wheel** | `gui_scroll` | ❌ No | ✅ Yes | Dispatches `WM_MOUSEWHEEL` with delta stepping. |
| **Window Display Mode** | `gui_set_window_mode` | ❌ No | ✅ Yes | Toggles `fullscreen` vs `windowed` using `Ctrl+Alt+Enter` key events. |
| **Clipboard Sync** | `gui_get_clipboard`, `gui_set_clipboard` | ✅ Yes | ❌ No | Interfaces Win32 clipboard API, synchronized into guest via VMware Tools. |

### B. Multimodal Image Output for Agent Vision

Tools returning screenshots emit standard Model Context Protocol multimodal content blocks in addition to local file paths:

```json
{
  "vmx_path": "C:\\Virtual Machines\\Ubuntu\\Ubuntu.vmx",
  "display_name": "Ubuntu",
  "backend_used": "mks",
  "screenshot_path": "C:\\Virtual Machines\\Ubuntu\\screenshots\\Ubuntu_20261113_214500.png",
  "width": 1920,
  "height": 1080,
  "file_size_bytes": 1048576,
  "timestamp": "2026-11-13T21:45:00Z",
  "content": [
    {
      "type": "text",
      "text": "Captured screenshot for VM 'Ubuntu' (1920x1080, MKS backend, 1048576 bytes)."
    },
    {
      "type": "image",
      "data": "iVBORw0KGgoAAAANSUhEUgA...",
      "mimeType": "image/png"
    }
  ]
}
```

This allows multimodal AI models (e.g. Gemini 2.5 / Claude 3.7 / GPT-4o) to visually inspect OS boot screens, BIOS setup, desktop icons, installer dialogs, and terminal outputs directly without secondary file read operations.

### C. HID Keyboard Scancode Mapping

`gui_send_key` and `gui_send_key_combination` accept standard key names translated to USB HID Usage Tables:
- Function Keys: `f1` (`0x3A`) through `f12` (`0x45`)
- Navigation: `enter` (`0x28`), `esc` (`0x29`), `tab` (`0x2B`), `space` (`0x2C`), `backspace` (`0x2A`), `delete` (`0x4C`)
- Cursor Keys: `up` (`0x52`), `down` (`0x51`), `left` (`0x50`), `right` (`0x4F`)
- Modifiers Bitmask: `ctrl` (`0x01`), `shift` (`0x02`), `alt` (`0x04`), `gui`/`win` (`0x08`)

---

## 5. Networking, Storage & Automated Installation Architecture (Phase 6)

### A. Virtual Networking Subsystem
- **VMnet Topology**: Supports VMnet0 (Bridged), VMnet1 (Host-only default), VMnet8 (NAT default), and custom virtual networks (VMnet2 through VMnet19).
- **Host Network Adapter Binding**: Queries Windows `Get-NetAdapter` and `Get-NetIPAddress` to dynamically correlate host interface aliases (e.g. `VMware Network Adapter VMnet8`), MAC addresses, and assigned IP subnets with hypervisor segments.
- **DHCP Leases & State**: Directly parses `C:\ProgramData\VMware\vmnetdhcp.conf` and `vmnetdhcp.leases` to map real-time allocated IPs, client hostnames, and expiration timestamps without requiring active guest credentials.
- **NAT Port Forwarding**: Parses and mutates `C:\ProgramData\VMware\vmnetnat.conf` (`[incomingtcp]` and `[incomingudp]`), enabling agents to expose guest services (SSH, HTTP, databases) to the host or external network with duplicate conflict validation and automatic backup preservation.
- **Reachability & Port Probing**: Performs asynchronous ICMP ping and multi-port TCP handshakes (e.g. 22 SSH, 5985 WinRM, 80 HTTP, 443 HTTPS) to verify end-to-end guest connectivity.

### B. Storage & VMDK Chain Integrity
- **Descriptor Parsing**: Supports standalone text descriptors and monolithic sparse headers (extracting embedded descriptors from binary `KDMV` / `0x564d444b` structures).
- **Snapshot Dependency Safety Gate**: Enforces strict validation (`DiskChainValidator.validate_safe_mutation`). Prohibits direct expansion, format conversion, or deletion of parent VMDK disks while dependent child snapshot delta disks (`-000001.vmdk`) exist.
- **Chain Continuity**: Verifies that every delta disk's `parentCID` matches its parent's `CID` and that all extent slices exist on disk.
- **vdiskmanager Integration**: Wraps native `vmware-vdiskmanager.exe` for disk creation (`-c`), expansion (`-x`), conversion (`-r`), and consistency auditing (`-R`, `-e`).
- **ISO Media Correlation**: Discovers local ISO installation images and inspects ISO 9660 primary volume descriptors (`CD001` magic at sector 16), cross-referencing which VMs currently mount each image.

### C. Reusable Automated Unattended OS Installation Engine
- **End-to-End Orchestration**: Ingests an `InstallationPlan` and coordinates:
  1. VM provisioning (Hardware Version 22).
  2. Hardware sizing (vCPU cores/sockets, RAM, UEFI firmware, Secure Boot).
  3. Virtual network adapter configuration (NAT / Bridged / Host-Only).
  4. ISO attachment to primary CD/DVD drive.
  5. Pure-Python virtual floppy synthesis (`unattended.flp`) injected as `floppy0:0`.
  6. BIOS/UEFI boot order configuration (`cdrom,hdd,floppy`).
  7. Automated credential vault enrollment.
  8. Background power-on and progress monitoring with periodic MKS framebuffer captures.
  9. Post-installation media ejection (`hw_eject_iso`).
  10. Verification of running OS via VMware Tools and network acquisition.
- **Distribution Profiles**:
  - **Ubuntu**: Generates cloud-init `user-data` and `meta-data` for automated Subiquity autoinstall.
  - **Debian**: Generates automated `preseed.cfg`.
  - **Fedora / RHEL**: Generates Kickstart `ks.cfg`.
  - **CachyOS / Arch Linux**: Generates automated bootstrap scripts.
  - **Windows 11 / Windows Server**: Generates `autounattend.xml` with automated partitioning, OOBE bypass, unattended admin account setup, and VM `LabConfig` registry bypasses (`BypassTPMCheck`, `BypassSecureBootCheck`, `BypassRAMCheck`, `BypassStorageCheck`).
- **Pure-Python 1.44MB FAT12 Floppy Builder**: `UnattendedMediaBuilder.create_fat12_floppy` creates bit-accurate standard FAT12 virtual floppy images containing unattended files directly in memory with zero external dependencies, compatible with Windows Setup and Linux preseed.

---

## 6. Autonomous Workflow Engine & Diagnostics Architecture (Phase 7)

### A. Autonomous Workflow Execution Engine (`WorkflowEngine`)
- **Execution Subsystem**: Designed as a reliable multi-step execution engine that empowers AI agent autonomy without replacing the agent's high-level planning.
- **Precondition Gates**: Evaluates boolean and async guards prior to action execution; halts immediately if environmental prerequisites are not satisfied, preventing destructive side effects.
- **Retry Policies**: Configurable per-step exponential or fixed backoff (`max_retries`, `retry_delay_sec`) for transient hypervisor or network contention.
- **Postcondition Verification**: Enforces rigorous state assertions (e.g. verifying disk files on filesystem, snapshot indices in `.vmsd`, VMX parameters re-parsed). Never reports success without positive verification.
- **Compensating Rollbacks**: Automatically tracks completed steps and executes reverse-order rollback handlers (`rollback=_handler`) whenever an intermediate step or postcondition check fails.
- **Structured Execution Reports (`WorkflowReport`)**: Returns duration metrics, granular step observations, failure step identifier, generated artifacts, and actionable remediation recommendations.

### B. Deep Hypervisor Diagnostics Subsystem
- **Runtime Log Analysis (`VMwareLogAnalyzer`)**:
  - Parses verbose and classic `vmware.log` / `mksSandbox.log` entries.
  - Automatically identifies Windows Hypervisor Platform (WHP) coexistence mode (`Hyper-V detected by CPUID`, `Syncing WHP TSCs`).
  - Categorizes error and panic signatures (storage locks, driver crashes, MKS failures).
  - Emits specific remediation steps based on error taxonomy.
- **VM Folder & Storage Audit (`VMFolderAnalyzer`)**:
  - Explains the exact functional role of every file in the VM bundle (`.vmx`, `.vmdk`, `.nvram`, `.vmsd`, `.vmss`, `.vmem`, `.log`, `.scoreboard`).
  - Detects stale `.lck` directories when a VM is powered off, preventing failed power-on events.
  - Aggregates true disk footprint and flags excessive snapshot delta fragmentation.
- **Network Root-Cause Diagnosis (`VMNetworkDiagnostics`)**:
  - Analyzes VMX network flags (`ethernet0.startConnected = "FALSE"`).
  - Verifies Windows host services (`VMnetDHCP`, `VMware NAT Service`).
  - Correlates MAC addresses to active DHCP leases in `vmnetdhcp.leases`.
  - Performs non-destructive TCP/ICMP reachability probing.
- **Host Virtualization Readiness (`HostVirtualizationDiagnostics`)**:
  - Audits host Hyper-V state, WHP coexistence support, VMware service health, and available storage volume headroom.
- **Unified Health Rating (`VMComprehensiveReporter`)**:
  - Synthesizes hardware topology, storage chains, networking diagnostics, folder footprint, and recent log patterns into a consolidated rating:
    - `HEALTHY`: All subsystems operating nominally.
    - `DEGRADED`: Minor non-critical anomalies (e.g. low storage warning, disconnected network adapter).
    - `CRITICAL`: Corrupted VMDK chain, stale lock collisions, or hypervisor panic.


