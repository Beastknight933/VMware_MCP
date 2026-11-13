# UNIVERSAL VMWARE WORKSTATION MCP: COMPLETE API REFERENCE

This document provides the formal Model Context Protocol (MCP) tool specifications for the **Universal VMware Workstation MCP Server** across Phases 1, 2, 3, and 4. All tools accept structured JSON arguments and return verified JSON payloads.

---

## 1. Summary of Exposed Tools (88 Tools Total)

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
