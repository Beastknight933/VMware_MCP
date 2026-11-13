# UNIVERSAL VMWARE WORKSTATION MCP: COMPLETE API REFERENCE

This document provides the formal Model Context Protocol (MCP) tool specifications for the **Universal VMware Workstation MCP Server** (Phase 1, Phase 2, and Phase 3). All tools accept structured JSON arguments and return verified JSON payloads.

---

## 1. Summary of Exposed Tools (63 Tools)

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

---

## 2. Tool Parameter & Schema Details

### VM Identification Principle
All VM operations accept a flexible `identifier` argument:
- Full path to `.vmx` file (e.g. `C:\Users\gaumi\Documents\Virtual Machines\Ubuntu 64-bit\Ubuntu 64-bit.vmx`).
- Registered GUI Display Name (e.g. `Ubuntu 64-bit`, case-insensitive).
- VM UUID (e.g. `56 4d 0a 70 1b a7 cb 55-a4 0e 23 27 33 c3 bf 7c`).
- Relative folder name inside default VMs directory.

### Dry-Run & Change Previews
All virtual hardware modification tools support `dry_run=true`. When `dry_run` is enabled, the tool performs full syntax, topology, dependency, and power-state validation, producing a `ChangePreviewResult` containing:
- `dry_run`: `true`
- `applied`: `false`
- `valid`: `true` or `false`
- `changes`: List of specific keys with `old_value`, `new_value`, and `action` (`add`, `update`, `remove`, `unchanged`).
- `warnings`: Actionable warnings (e.g. recommended RAM boundaries, controller activation notices).
- `errors`: Blocker messages (e.g. attempting to change firmware while VM is running, invalid CPU divisor).

---

### `hw_get_cpu` & `hw_set_cpu`
Inspect and configure CPU topology and nested virtualization.
- **Parameters (`hw_set_cpu`)**:
  - `identifier` (string, required): VM identifier.
  - `vcpus` (integer, optional): Total virtual CPUs (must be divisible by `cores_per_socket`).
  - `cores_per_socket` (integer, optional): Virtual cores per socket.
  - `hotadd` (boolean, optional): Enable CPU hot-add while VM is powered on.
  - `vhv_enabled` (boolean, optional): Enable Intel VT-x/AMD-V nested hardware virtualization.
  - `vpmc_enabled` (boolean, optional): Enable virtual CPU performance monitoring counters.
  - `dry_run` (boolean, optional, default: `false`): Preview changes without modifying configuration.
  - `force` (boolean, optional, default: `false`): Bypass non-fatal validation warnings.

---

### `hw_get_memory` & `hw_set_memory`
Inspect and configure virtual machine RAM capacity.
- **Parameters (`hw_set_memory`)**:
  - `identifier` (string, required): VM identifier.
  - `memory_mb` (integer, required): RAM allocated in MB (must be >= 4MB, recommended multiple of 4).
  - `hotadd` (boolean, optional): Enable RAM hot-add while VM is powered on.
  - `dry_run` (boolean, optional, default: `false`): Preview changes without writing to disk.

---

### `hw_get_firmware` & `hw_set_firmware`
Inspect and configure boot firmware, Secure Boot, and virtual TPM.
- **Parameters (`hw_set_firmware`)**:
  - `identifier` (string, required): VM identifier.
  - `firmware` (string, optional, enum: `["bios", "efi"]`): Firmware type.
  - `secure_boot` (boolean, optional): Enable UEFI Secure Boot (automatically configures `firmware="efi"`).
  - `vtpm` (boolean, optional): Enable virtual Trusted Platform Module.
  - `dry_run` (boolean, optional, default: `false`): Preview changes.

---

### `hw_list_disks`, `hw_attach_disk` & `hw_detach_disk`
Inspect, attach, and detach virtual hard disks.
- **Parameters (`hw_attach_disk`)**:
  - `identifier` (string, required): VM identifier.
  - `node` (string, required): Storage bus node (`scsi0:0`, `nvme0:0`, `sata0:0`, `ide0:0`).
  - `vmdk_path` (string, required): Path to `.vmdk` file.
  - `mode` (string, optional, default: `"persistent"`): `persistent`, `independent-persistent`, `independent-nonpersistent`.
  - `dry_run` (boolean, optional, default: `false`): Preview changes.

---

### `hw_create_and_attach_disk` & `hw_expand_disk`
Provisions brand new virtual disks and expands existing disk capacity using `vmware-vdiskmanager`.
- **Parameters (`hw_create_and_attach_disk`)**:
  - `identifier` (string, required): VM identifier.
  - `node` (string, required): Target storage node (e.g. `scsi0:1`).
  - `size_gb` (float, required): Disk capacity in Gigabytes.
  - `adapter_type` (string, optional, default: `"lsilogic"`): Adapter architecture (`lsilogic`, `ide`, `buslogic`).
  - `disk_type` (integer, optional, default: `0`): `0` = single growable, `1` = split growable, `2` = preallocated.
  - `filename` (string, optional): Custom VMDK path (defaults to auto-generated path in VM directory).
  - `dry_run` (boolean, optional, default: `false`): Preview operation.

---

### `hw_attach_iso` & `hw_eject_iso`
Mount and eject ISO disc images on optical CD/DVD drives.
- **Parameters (`hw_attach_iso`)**:
  - `identifier` (string, required): VM identifier.
  - `node` (string, required): Target optical drive node (e.g. `sata0:1`, `ide1:0`).
  - `iso_path` (string, required): Path to `.iso` disk image.
  - `start_connected` (boolean, optional, default: `true`): Connect at boot.
  - `autodetect` (boolean, optional, default: `false`): Auto-detect physical drive media.

---

### `hw_list_network_adapters` & `hw_set_network_adapter`
Inspect and configure virtual network adapters (vNICs).
- **Parameters (`hw_set_network_adapter`)**:
  - `identifier` (string, required): VM identifier.
  - `index` (integer, optional, default: `0`): Adapter index (`0` for `ethernet0`, up to `9`).
  - `connection_type` (string, optional, enum: `["nat", "bridged", "hostonly", "custom"]`): Network mode.
  - `vnet` (string, optional): Specific VMnet binding (e.g. `vmnet1`, `vmnet8`).
  - `virtual_dev` (string, optional, enum: `["e1000", "e1000e", "vmxnet3"]`): Driver model.
  - `mac_address_type` (string, optional, enum: `["generated", "static"]`): MAC allocation mode.
  - `mac_address` (string, optional): Static MAC address (format `00:50:56:XX:XX:XX`).
  - `start_connected` (boolean, optional): Connect at power on.
  - `wake_on_pck_recv` (boolean, optional): Wake-on-LAN.

---

### `hw_get_display` & `hw_set_display`
Inspect and configure 3D graphics acceleration, VRAM, and monitor count.
- **Parameters (`hw_set_display`)**:
  - `identifier` (string, required): VM identifier.
  - `enable_3d` (boolean, optional): Enable hardware 3D acceleration.
  - `vram_mb` (integer, optional): VRAM size in MB (32MB to 8192MB).
  - `num_displays` (integer, optional): Number of monitors (1 to 4).

---

### `hw_configure_usb`, `hw_configure_sound`, `hw_configure_serial`, `hw_configure_parallel`
Configure peripheral devices.
- `hw_configure_usb`: Configure USB `1.1`, `2.0`, `3.0`, or `3.1` (xHCI).
- `hw_configure_sound`: Configure virtual audio card (`hdaudio` or `es1371`).
- `hw_configure_serial`: Configure serial COM port (`pipe`, `file`, `device`, named pipes, yield on MSR).
- `hw_configure_parallel`: Configure parallel LPT port (`file`, `device`).

---

### `hw_configure_shared_folder` & `hw_remove_shared_folder`
Configure Host-Guest Shared Folders (HGFS) with simultaneous offline VMX persistence and live runtime synchronization via `vmrun`.
- **Parameters (`hw_configure_shared_folder`)**:
  - `identifier` (string, required): VM identifier.
  - `share_name` (string, required): Share name inside the guest.
  - `host_path` (string, required): Host directory path.
  - `guest_name` (string, optional): Mount name in guest.
  - `read_only` (boolean, optional, default: `false`): Read-only permission.
  - `enabled` (boolean, optional, default: `true`): Enable status.

---

### `vm_set_config_entry` & `vm_remove_config_entry`
Low-level atomic configuration tools using `dictTool` with timestamped automatic backups and validation.
- **Parameters (`vm_set_config_entry`)**:
  - `identifier` (string, required): VM identifier.
  - `key` (string, required): VMX configuration key name.
  - `value` (string, required): Value string.
  - `dry_run` (boolean, optional, default: `false`): Preview change.
  - `force` (boolean, optional, default: `false`): Bypass non-fatal validation warnings.
