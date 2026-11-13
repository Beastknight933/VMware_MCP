# Universal VMware Workstation MCP - Comprehensive Tool Catalog

This catalog provides a complete, authoritative reference for all **131 MCP tools** exposed by the Universal VMware Workstation MCP Server.

## Summary of Subsystems

| Subsystem | Prefix | Tool Count | Primary Responsibilities |
| :--- | :--- | :--- | :--- |
| **Hypervisor & Infrastructure** | `vmware_*` | 7 | Hypervisor version detection, health monitoring, service status, host capability discovery |
| **Virtual Machine Management** | `vm_*` | 25 | VM enumeration, creation, cloning, power lifecycle, snapshot tree, inventory registration |
| **Virtual Hardware & Devices** | `hw_*` | 31 | CPU/RAM compute, firmware (BIOS/UEFI/vTPM), disk controllers, NICs, USB, serial/parallel, shared folders |
| **In-Guest OS Automation** | `guest_*` | 25 | Multi-platform command execution, process supervisor, file transfer, credential vault, OS inspection |
| **GUI & Multimodal Vision** | `gui_*` | 14 | Headless MKS framebuffer capture (base64 PNG for vision), mouse click/move, keyboard typing, clipboard |
| **Virtual Networking** | `net_*` | 8 | VMnet enumeration, DHCP lease table, NAT port forwarding, connectivity test, network diagnostics |
| **Virtual Storage & ISOs** | `storage_*` | 9 | VMDK creation, expansion, format conversion, chain validation, ISO inspection and attachment |
| **Automated OS Installation** | `install_*` | 2 | Cloud-init, Preseed, Kickstart, Windows Autounattend generation and automated unattended deployment |
| **Autonomous Workflow Engine** | `workflow_*` | 5 | Multi-step workflows with preconditions, postconditions, compensating rollbacks, and recovery |
| **Deep Diagnostics Subsystem** | `diagnose_*` | 5 | vmware.log parser, Hyper-V/WHP conflict detector, VM folder bundle inspector, connectivity tester |
| **Total** | | **131** | **Complete Universal Hypervisor Platform** |

---

## Hypervisor & Infrastructure (7 Tools)

### `vmware_detect_installation`
**Description**: Inspect Windows registry and filesystem to detect VMware Workstation installation, install path, and core binaries.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `force_refresh` | `boolean` | ❌ No |  |

### `vmware_get_capabilities`
**Description**: Report hypervisor capability flags, available execution engines (vmrun, vmcli, dictTool), and feature matrix.

*This tool accepts no parameters.*

### `vmware_get_diagnostics`
**Description**: Fetch deep diagnostics including binary accessibility, audit log state, service states, and system recommendations.

*This tool accepts no parameters.*

### `vmware_get_host_information`
**Description**: Retrieve host system platform metrics, Hyper-V coexistence details, and active running VMs.

*This tool accepts no parameters.*

### `vmware_get_version`
**Description**: Retrieve the exact VMware Workstation version, build number, and release series (e.g. 25H2).

*This tool accepts no parameters.*

### `vmware_health`
**Description**: Execute a full diagnostic health check of the VMware installation, essential services, binaries, and host compatibility.

*This tool accepts no parameters.*

### `vmware_list_services`
**Description**: Query the live execution status of all VMware Windows host daemons (Authd, DHCP, NAT, USB).

*This tool accepts no parameters.*

---

## Virtual Machine Management & Lifecycle (25 Tools)

### `vm_clone`
**Description**: Clone an existing VM to create a full independent copy or a lightweight linked clone.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `source` | `string` | ✅ Yes | Source VM identifier or .vmx path |
| `destination_vmx` | `string` | ✅ Yes | Full path to target .vmx destination |
| `clone_type` | `string` | ❌ No | 'full' (independent copy) or 'linked' (fast, snapshot-based) |
| `snapshot_name` | `any` | ❌ No | Snapshot base name (required if clone_type is 'linked') |
| `clone_name` | `any` | ❌ No | Optional custom display name for the clone |

### `vm_close_gui`
**Description**: Close this virtual machine tab inside the VMware Workstation GUI interface.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `vm_create`
**Description**: Create and provision a new virtual machine from scratch with hardware version 22 and registered disk.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `name` | `string` | ✅ Yes | Display name of the new virtual machine |
| `guest_os` | `string` | ❌ No | Guest OS type (e.g. ubuntu-64, other6xlinux-64, windows11-64) |
| `target_dir` | `any` | ❌ No | Optional directory path for VM files |
| `vcpus` | `integer` | ❌ No | Number of virtual CPUs (default: 2) |
| `memory_mb` | `integer` | ❌ No | Memory in megabytes (default: 2048) |
| `disk_size_gb` | `integer` | ❌ No | Virtual disk capacity in GB (default: 20) |
| `firmware` | `string` | ❌ No | Boot firmware: 'efi' or 'bios' (default: efi) |

### `vm_delete`
**Description**: Permanently delete a virtual machine and its disk files. Requires explicit confirmation safety token.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `confirm_destruction` | `boolean` | ❌ No | Must be explicitly set to True to confirm deletion |
| `target_name_match` | `any` | ❌ No | Must match the VM's display name to confirm target |

### `vm_get_config`
**Description**: Inspect low-level VMX configuration dictionary or query specific configuration parameters.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `keys` | `any` | ❌ No | Optional list of specific VMX keys to query |

### `vm_get_info`
**Description**: Retrieve comprehensive hardware topology, virtual disks, network interfaces, and tools status for a VM.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or full .vmx file path |

### `vm_get_state`
**Description**: Inspect real-time execution state, lock contention, active PIDs, and encryption flags of a VM.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `vm_list`
**Description**: Enumerate all virtual machines on the host, combining active running VMs with registered inventory and known directories.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `include_offline` | `boolean` | ❌ No |  |

### `vm_open_gui`
**Description**: Open the VMware Workstation graphical desktop application window showing this virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `vm_pause`
**Description**: Temporarily freeze virtual CPU clocks without writing memory to disk.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `vm_power_off`
**Description**: Power off a virtual machine (graceful guest shutdown with 'soft' mode, or immediate power cut with 'hard' mode).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `mode` | `string` | ❌ No | 'soft' (graceful OS shutdown via Tools) or 'hard' (forced immediate cut) |
| `timeout_sec` | `number` | ❌ No | Timeout in seconds for soft shutdown before failing |

### `vm_power_on`
**Description**: Power on a virtual machine headlessly (background) or in the visible VMware Workstation GUI.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `headless` | `boolean` | ❌ No | Whether to run headlessly without a GUI window (default: True) |

### `vm_register`
**Description**: Register an existing .vmx virtual machine into the VMware Workstation GUI library (inventory.vmls).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `vmx_path` | `string` | ✅ Yes | Full path to the .vmx file to register |
| `display_name` | `any` | ❌ No | Optional custom display name in GUI library |

### `vm_remove_config_entry`
**Description**: Safely remove an arbitrary configuration key from the VMX file using dictTool with automatic backup.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `key` | `string` | ✅ Yes | VMX configuration key name to delete |
| `dry_run` | `boolean` | ❌ No | Preview configuration change without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `vm_restart`
**Description**: Reboot a running virtual machine ('soft' graceful restart or 'hard' power reset).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `mode` | `string` | ❌ No | 'soft' (graceful OS reboot) or 'hard' (immediate reset switch) |

### `vm_resume`
**Description**: Resume execution of a suspended virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `vm_set_config_entry`
**Description**: Safely set or update any arbitrary VMX configuration key using dictTool with automatic backup, validation, and post-verification.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `key` | `string` | ✅ Yes | VMX configuration key name (e.g. 'gui.fitGuestUsing', 'isolation.tools.copy.disable') |
| `value` | `string` | ✅ Yes | Value string to assign to the key |
| `dry_run` | `boolean` | ❌ No | Preview configuration change without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `vm_snapshot_create`
**Description**: Create a point-in-time snapshot of the virtual machine state and memory.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `name` | `string` | ✅ Yes | Name for the new snapshot (no slashes) |
| `description` | `any` | ❌ No | Optional descriptive note for the snapshot |

### `vm_snapshot_delete`
**Description**: Delete a virtual machine snapshot and merge its delta disk tree back into parent storage.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `name` | `string` | ✅ Yes | Exact snapshot name to delete |
| `and_delete_children` | `boolean` | ❌ No | Whether to delete child snapshots recursively |

### `vm_snapshot_list`
**Description**: List all snapshots for a virtual machine, including the snapshot tree hierarchy, timestamps, and descriptions.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `vm_snapshot_rename`
**Description**: Rename an existing snapshot title or update its description without modifying disk data.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `current_name` | `string` | ✅ Yes | Current name of the snapshot |
| `new_name` | `string` | ✅ Yes | New title for the snapshot |
| `new_description` | `any` | ❌ No | Optional updated description |

### `vm_snapshot_revert`
**Description**: Revert virtual machine state to a designated snapshot, discarding state changes since the snapshot.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `name` | `string` | ✅ Yes | Exact snapshot name to revert to |

### `vm_suspend`
**Description**: Suspend a running virtual machine, saving execution and memory state to a .vmss checkpoint file.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `mode` | `string` | ❌ No | 'soft' or 'hard' suspend |

### `vm_unpause`
**Description**: Unfreeze virtual CPU clocks and resume execution of a paused virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `vm_unregister`
**Description**: Remove a virtual machine from the VMware Workstation GUI library without deleting any disk files.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

---

## Virtual Hardware & Device Configuration (31 Tools)

### `hw_attach_disk`
**Description**: Attach an existing VMDK virtual disk to a specified storage node (e.g. 'scsi0:0', 'nvme0:0', 'sata0:0').

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `node` | `string` | ✅ Yes | Storage bus node (e.g. 'scsi0:0', 'nvme0:0', 'sata0:0') |
| `vmdk_path` | `string` | ✅ Yes | Path to existing .vmdk file (relative to VMX or absolute) |
| `mode` | `string` | ❌ No | Disk mode: 'persistent', 'independent-persistent', 'independent-nonpersistent' |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `hw_attach_iso`
**Description**: Mount an ISO disk image to an optical CD/DVD drive (e.g. 'sata0:1', 'ide1:0').

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `node` | `string` | ✅ Yes | Target optical drive node (e.g. 'sata0:1', 'ide1:0') |
| `iso_path` | `string` | ✅ Yes | Path to .iso file |
| `start_connected` | `boolean` | ❌ No | Connect drive automatically on VM power on |
| `autodetect` | `boolean` | ❌ No | Auto-detect physical media |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_configure_floppy`
**Description**: Configure or attach a virtual floppy disk drive and .flp disk image.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `index` | `integer` | ❌ No | Floppy drive index (0 for floppy0) |
| `image_path` | `any` | ❌ No | Path to .flp floppy disk image |
| `present` | `boolean` | ❌ No | Enable or disable floppy drive |
| `start_connected` | `boolean` | ❌ No | Connect floppy drive on VM power on |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_configure_parallel`
**Description**: Configure a virtual parallel (LPT) port.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `index` | `integer` | ❌ No | Parallel port index (0 for parallel0) |
| `file_type` | `string` | ❌ No | Port backing type ('file' or 'device') |
| `file_name` | `any` | ❌ No | Output file path or physical device name (e.g. 'LPT1') |
| `present` | `boolean` | ❌ No | Enable parallel port |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_configure_serial`
**Description**: Configure a virtual serial (COM) port connected to a named pipe, file, or physical port.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `index` | `integer` | ❌ No | Serial port index (0 for serial0, 1 for serial1) |
| `file_type` | `string` | ❌ No | Port backing type: 'pipe', 'file', or 'device' |
| `file_name` | `string` | ❌ No | Named pipe path or output file path |
| `pipe_endpoint` | `string` | ❌ No | Named pipe role: 'server' or 'client' |
| `yield_on_msr` | `boolean` | ❌ No | Yield CPU time during polled I/O |
| `present` | `boolean` | ❌ No | Enable serial port |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_configure_shared_folder`
**Description**: Configure or mount a Host-Guest Shared Folder (HGFS). Handles both offline VMX setup and live runtime synchronization.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `share_name` | `string` | ✅ Yes | Unique identifier name for the share in the guest |
| `host_path` | `string` | ✅ Yes | Directory path on the Windows host to share |
| `guest_name` | `any` | ❌ No | Mount name inside the guest (defaults to share_name) |
| `read_only` | `boolean` | ❌ No | Read-only access permission |
| `enabled` | `boolean` | ❌ No | Enable or disable the share |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_configure_sound`
**Description**: Configure virtual audio card (e.g. High Definition Audio 'hdaudio' or 'es1371').

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `virtual_dev` | `string` | ❌ No | Virtual sound hardware model ('hdaudio' or 'es1371') |
| `present` | `boolean` | ❌ No | Enable or disable virtual sound adapter |
| `autodetect` | `boolean` | ❌ No | Automatically connect to host default audio output |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_configure_usb`
**Description**: Configure virtual USB controller architecture (USB 1.1, USB 2.0, USB 3.0, USB 3.1 xHCI).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `usb_version` | `string` | ❌ No | USB architecture standard ('1.1', '2.0', '3.0', '3.1') |
| `present` | `boolean` | ❌ No | Enable or disable USB controller in VM |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_create_and_attach_disk`
**Description**: Create a new virtual disk file via vmware-vdiskmanager and attach it to the virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `node` | `string` | ✅ Yes | Target storage node (e.g. 'scsi0:1', 'nvme0:1') |
| `size_gb` | `number` | ✅ Yes | Disk capacity in Gigabytes (GB) |
| `adapter_type` | `string` | ❌ No | Adapter type ('lsilogic', 'ide', 'buslogic') |
| `disk_type` | `integer` | ❌ No | VMDK type (0: single growable, 1: split growable, 2: preallocated) |
| `filename` | `any` | ❌ No | Custom VMDK filename (default: auto-generated based on VM name and node) |
| `dry_run` | `boolean` | ❌ No | Preview operation without creating disk on disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_detach_disk`
**Description**: Detach a virtual disk from a storage node (does not delete the underlying VMDK file).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `node` | `string` | ✅ Yes | Storage bus node to detach (e.g. 'scsi0:1') |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `hw_eject_iso`
**Description**: Eject an ISO disk image from a virtual CD/DVD drive.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `node` | `string` | ✅ Yes | Target optical drive node (e.g. 'sata0:1') |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_expand_disk`
**Description**: Expand an existing virtual disk (.vmdk) to a larger capacity using vmware-vdiskmanager.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `vmdk_path` | `string` | ✅ Yes | Absolute path to the .vmdk file to expand |
| `new_capacity_gb` | `number` | ✅ Yes | New expanded disk capacity in Gigabytes (must exceed current capacity) |

### `hw_get_compatibility`
**Description**: Inspect virtual hardware compatibility version, guest OS identifier, and VM display name.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_get_cpu`
**Description**: Inspect virtual CPU count, cores per socket, socket allocation, hot-add, and nested virtualization settings.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_get_display`
**Description**: Inspect virtual display adapter, 3D hardware acceleration status, VRAM size, and monitor count.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_get_firmware`
**Description**: Inspect boot firmware architecture (BIOS or UEFI), Secure Boot status, and virtual TPM.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_get_memory`
**Description**: Inspect virtual RAM capacity in MB and GB, and memory hot-add setting.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_list_controllers`
**Description**: List all virtual storage controllers (SCSI, SATA, NVMe, IDE) configured in the virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_list_disks`
**Description**: Inspect and list all attached virtual hard disks, their bus nodes (e.g. scsi0:0), and sizes.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_list_network_adapters`
**Description**: Inspect and list all virtual network adapters (vNICs, ethernet0-9), network modes, and MAC addresses.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_list_optical_drives`
**Description**: Inspect and list all CD/DVD optical drives in the virtual machine and mounted ISO media.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_list_shared_folders`
**Description**: Inspect and list all Host-Guest Shared Folders (HGFS) configured for the virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `hw_remove_network_adapter`
**Description**: Disable and remove a virtual network adapter from the virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `index` | `integer` | ✅ Yes | Adapter index to remove (0-9) |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation rules |

### `hw_remove_shared_folder`
**Description**: Remove a Host-Guest Shared Folder (HGFS) from the virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `share_name` | `string` | ✅ Yes | Name of the shared folder to remove |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass validation |

### `hw_set_compatibility`
**Description**: Configure virtual hardware version (e.g. 21, 22), guest OS type, and display name.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `hw_version` | `any` | ❌ No | VMware virtual hardware version (e.g. 21 for Workstation 17/25H2) |
| `guest_os` | `any` | ❌ No | Target guest OS identifier (e.g. 'cachyos-64', 'windows11-64') |
| `display_name` | `any` | ❌ No | Friendly display name in VMware inventory |
| `annotation` | `any` | ❌ No | User documentation notes |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `hw_set_controller`
**Description**: Configure or add a virtual storage controller (e.g. enable NVMe, change SCSI model to pvscsi/lsilogic).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `controller_type` | `string` | ✅ Yes | Storage bus architecture ('scsi', 'sata', 'nvme', 'ide') |
| `index` | `integer` | ❌ No | Controller index (e.g. 0 for scsi0 or nvme0) |
| `virtual_dev` | `any` | ❌ No | SCSI controller model (e.g. 'lsilogic', 'pvscsi', 'lsisas1068') |
| `present` | `boolean` | ❌ No | Whether controller is enabled |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `hw_set_cpu`
**Description**: Configure virtual CPU count, cores per socket, hot-add, Intel VT-x/AMD-V nested virtualization, and vPMC.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `vcpus` | `any` | ❌ No | Total virtual CPUs allocated to the VM (e.g. 2, 4, 8) |
| `cores_per_socket` | `any` | ❌ No | Cores per virtual socket (vcpus must be divisible by this) |
| `hotadd` | `any` | ❌ No | Enable CPU hot-add capability while VM is running |
| `vhv_enabled` | `any` | ❌ No | Enable Intel VT-x/AMD-V nested virtualization in guest |
| `vpmc_enabled` | `any` | ❌ No | Enable virtual CPU performance monitoring counters |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `hw_set_display`
**Description**: Configure virtual display parameters, 3D graphics acceleration, and video RAM (VRAM) allocation.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `enable_3d` | `any` | ❌ No | Enable or disable 3D graphics acceleration |
| `vram_mb` | `any` | ❌ No | Allocated VRAM in Megabytes (MB, e.g. 256, 512, 1024, 2048) |
| `num_displays` | `any` | ❌ No | Number of virtual monitors (1-4) |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `hw_set_firmware`
**Description**: Configure boot firmware (BIOS or UEFI), UEFI Secure Boot, and virtual TPM (vTPM).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `firmware` | `any` | ❌ No | Boot firmware architecture ('bios' or 'efi') |
| `secure_boot` | `any` | ❌ No | Enable UEFI Secure Boot (requires firmware='efi') |
| `vtpm` | `any` | ❌ No | Enable virtual Trusted Platform Module (vTPM) |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `hw_set_memory`
**Description**: Configure virtual RAM allocation in Megabytes (MB) and memory hot-add.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `memory_mb` | `integer` | ✅ Yes | Virtual RAM capacity in Megabytes (MB, e.g. 2048, 4096, 8192) |
| `hotadd` | `any` | ❌ No | Enable memory hot-add capability while VM is running |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

### `hw_set_network_adapter`
**Description**: Configure or add a virtual network adapter (NAT, Bridged, Host-Only, Custom VMnet, vmxnet3/e1000e, static/generated MAC).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `index` | `integer` | ❌ No | Adapter index (0 for ethernet0, 1 for ethernet1, up to 9) |
| `connection_type` | `any` | ❌ No | Mode: 'nat', 'bridged', 'hostonly', 'custom' |
| `vnet` | `any` | ❌ No | Virtual network switch binding (e.g. 'vmnet1', 'vmnet8') |
| `virtual_dev` | `any` | ❌ No | Adapter driver model ('e1000', 'e1000e', 'vmxnet3') |
| `mac_address_type` | `any` | ❌ No | 'generated' or 'static' |
| `mac_address` | `any` | ❌ No | Static MAC address (e.g. '00:50:56:12:34:56') |
| `start_connected` | `any` | ❌ No | Connect adapter automatically on VM power on |
| `present` | `boolean` | ❌ No | Whether network adapter is enabled |
| `wake_on_pck_recv` | `any` | ❌ No | Enable Wake-on-LAN / packet receive |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |
| `force` | `boolean` | ❌ No | Bypass non-critical validation rules |

---

## In-Guest OS Automation & File Management (25 Tools)

### `guest_check_readiness`
**Description**: Discover if in-guest execution is ready, check VMware Tools status, IP discovery, SSH, WinRM, and diagnose missing prerequisites.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `guest_copy_from`
**Description**: Copy a file from the guest virtual machine filesystem to the Windows host filesystem.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `guest_path` | `string` | ✅ Yes | Source file path inside the guest |
| `host_path` | `string` | ✅ Yes | Destination path on the host |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_copy_to`
**Description**: Copy a file from the Windows host filesystem into the guest virtual machine filesystem.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `host_path` | `string` | ✅ Yes | Source file path on the host |
| `guest_path` | `string` | ✅ Yes | Destination path inside the guest |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_create_directory`
**Description**: Create a directory inside the guest virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `guest_path` | `string` | ✅ Yes | Directory path to create |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_delete_directory`
**Description**: Delete a directory inside the guest operating system.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `guest_path` | `string` | ✅ Yes | Directory path in guest to delete |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_delete_file`
**Description**: Delete a file inside the guest operating system.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `guest_path` | `string` | ✅ Yes | File path in guest to delete |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_exec`
**Description**: Execute an arbitrary command inside a Linux or Windows guest with working directory support, stdout, stderr, and exit code capture.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `command` | `string` | ✅ Yes | Executable name or shell command to run |
| `args` | `any` | ❌ No | Command arguments |
| `working_dir` | `any` | ❌ No | Initial working directory inside guest |
| `profile_name` | `any` | ❌ No | Stored credential profile to use |
| `username` | `any` | ❌ No | Ad-hoc guest OS username |
| `password` | `any` | ❌ No | Ad-hoc guest OS password |
| `backend` | `string` | ❌ No | Execution backend: 'auto', 'tools', 'ssh', or 'winrm' |
| `timeout_sec` | `number` | ❌ No | Execution timeout in seconds |

### `guest_exec_script`
**Description**: Execute a multi-line script (bash, sh, PowerShell, or batch) inside the guest OS.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `script_content` | `string` | ✅ Yes | Full text of script to execute |
| `interpreter` | `any` | ❌ No | Interpreter path (e.g. '/bin/bash', 'powershell.exe') |
| `working_dir` | `any` | ❌ No | Working directory inside guest |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Ad-hoc guest username |
| `password` | `any` | ❌ No | Ad-hoc guest password |
| `backend` | `string` | ❌ No | Backend ('auto', 'tools', 'ssh', 'winrm') |
| `timeout_sec` | `number` | ❌ No | Execution timeout in seconds |

### `guest_get_disk_usage`
**Description**: Inspect guest filesystem partitions, mount points, and available disk capacity.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_get_ip_address`
**Description**: Retrieve the IP address of the guest virtual machine via VMware Tools or DHCP lease correlation.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `wait_for_ip` | `boolean` | ❌ No | Whether to wait up to timeout_sec for IP assignment |
| `timeout_sec` | `number` | ❌ No | Timeout in seconds when waiting for IP |

### `guest_get_os_info`
**Description**: Inspect guest operating system details (distribution, kernel, architecture, and hostname).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_kill_process`
**Description**: Terminate a process inside the guest operating system by PID.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `pid` | `integer` | ✅ Yes | Process ID to terminate |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_list_credentials`
**Description**: List stored guest operating system credential profiles with passwords safely redacted.

*This tool accepts no parameters.*

### `guest_list_directory`
**Description**: List files and subdirectories inside a guest directory.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `guest_path` | `string` | ✅ Yes | Directory path inside guest |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_list_processes`
**Description**: List all active processes running inside the guest operating system (PID, name, owner, command line).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_list_services`
**Description**: Inspect running system services in the guest OS (systemd / Windows Services).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_list_users`
**Description**: Inspect user accounts and shell configurations in the guest OS.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_poll_process`
**Description**: Poll status, exit code, stdout, and stderr of a background command started with guest_start_process.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `job_id` | `string` | ✅ Yes | Job identifier returned by guest_start_process |

### `guest_read_file`
**Description**: Read text contents of a file inside the guest filesystem.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `guest_path` | `string` | ✅ Yes | Path to file in guest |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |
| `max_bytes` | `integer` | ❌ No | Maximum bytes to read (default 1MB) |

### `guest_remove_credential`
**Description**: Remove a guest credential profile from the vault.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `profile_name` | `string` | ✅ Yes | Profile name to remove |

### `guest_set_credential`
**Description**: Store encrypted guest operating system credentials in the isolated credential vault. Never leaks passwords in logs.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `profile_name` | `string` | ✅ Yes | Unique profile identifier (e.g. 'ubuntu_root', 'win_admin', 'default') |
| `username` | `string` | ✅ Yes | Username inside the guest operating system |
| `password` | `any` | ❌ No | Plaintext password inside guest (immediately encrypted with AES-128-CBC) |
| `private_key_path` | `any` | ❌ No | Path to SSH private key file on host |
| `os_type` | `string` | ❌ No | Guest OS type: 'linux', 'windows', or 'auto' |
| `auth_mechanism` | `string` | ❌ No | Preferred backend: 'tools', 'ssh', 'winrm', or 'auto' |
| `associated_vms` | `any` | ❌ No | List of VM names or paths to automatically bind to this profile |

### `guest_start_process`
**Description**: Launch an asynchronous long-running process in the guest and receive a polling job ID.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `command` | `string` | ✅ Yes | Command or program to start in background |
| `args` | `any` | ❌ No | Command arguments |
| `working_dir` | `any` | ❌ No | Working directory in guest |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

### `guest_tools_install`
**Description**: Trigger VMware Tools installation (mounts the VMware Tools ISO image to the guest virtual CD drive).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `guest_tools_status`
**Description**: Inspect VMware Tools installation and execution status ('running', 'installed', 'uninstalled').

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `guest_write_file`
**Description**: Create or overwrite/append text content in a file inside the guest filesystem.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `guest_path` | `string` | ✅ Yes | Path to file in guest |
| `content` | `string` | ✅ Yes | Text content to write |
| `append` | `boolean` | ❌ No | Whether to append to existing content |
| `profile_name` | `any` | ❌ No | Stored credential profile |
| `username` | `any` | ❌ No | Guest username |
| `password` | `any` | ❌ No | Guest password |

---

## GUI Automation & Multimodal Display (14 Tools)

### `gui_capture_screenshot`
**Description**: Capture the current virtual machine display frame buffer as a PNG image with multimodal base64 content for agent vision.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `output_path` | `any` | ❌ No | Optional host path to save PNG file (default: auto in VM folder) |
| `backend` | `string` | ❌ No | Capture backend: 'auto', 'mks' (headless framebuffer), or 'tools' |
| `include_base64` | `boolean` | ❌ No | Whether to include base64-encoded PNG image data for agent visual reasoning |

### `gui_click`
**Description**: Click the mouse at specified (x, y) coordinates within the VMware Workstation VM viewport.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `x` | `integer` | ✅ Yes | Horizontal pixel coordinate |
| `y` | `integer` | ✅ Yes | Vertical pixel coordinate |
| `button` | `string` | ❌ No | Mouse button: 'left', 'right', or 'middle' |

### `gui_configure_vnc`
**Description**: Enable or configure VMware Workstation's native headless VNC server in the VMX for direct RFB protocol access.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `enabled` | `boolean` | ❌ No | Enable or disable headless VNC server |
| `port` | `integer` | ❌ No | VNC RFB listening port (default 5900) |
| `password` | `any` | ❌ No | Optional VNC access password |
| `dry_run` | `boolean` | ❌ No | Preview configuration changes without modifying disk |

### `gui_double_click`
**Description**: Double-click the left mouse button at (x, y) coordinates within the VM viewport.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `x` | `integer` | ✅ Yes | Horizontal pixel coordinate |
| `y` | `integer` | ✅ Yes | Vertical pixel coordinate |

### `gui_get_clipboard`
**Description**: Read current text content from the clipboard (synchronized with the guest VM when VMware Tools is active).

*This tool accepts no parameters.*

### `gui_get_display_state`
**Description**: Inspect current display parameters, open VMware Workstation GUI window handles, VNC configuration, and capture backends.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `gui_move_mouse`
**Description**: Move the mouse pointer to (x, y) coordinates within the VMware Workstation VM viewport.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `x` | `integer` | ✅ Yes | Horizontal pixel coordinate (0 to viewport width) |
| `y` | `integer` | ✅ Yes | Vertical pixel coordinate (0 to viewport height) |

### `gui_scroll`
**Description**: Scroll the mouse wheel at (x, y) coordinates within the VM viewport (positive delta = up, negative = down).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `delta` | `integer` | ✅ Yes | Scroll amount: positive for scroll up, negative for scroll down (e.g. +3, -3) |
| `x` | `any` | ❌ No | Optional horizontal coordinate (default: viewport center) |
| `y` | `any` | ❌ No | Optional vertical coordinate (default: viewport center) |

### `gui_send_key`
**Description**: Send an individual keyboard key press to the virtual machine (works at BIOS/UEFI, GRUB, and OS boot).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `key` | `string` | ✅ Yes | Key name: 'enter', 'tab', 'esc', 'f1'-'f12', 'up', 'down', 'left', 'right', 'space', letters, numbers |
| `modifier` | `any` | ❌ No | Optional modifier key: 'ctrl', 'shift', 'alt', 'gui' |

### `gui_send_key_combination`
**Description**: Send a key combination (e.g. ['ctrl', 'alt', 'del'], ['alt', 'f4'], ['ctrl', 'c']) to the virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `keys` | `array` | ✅ Yes | List of keys in combination, e.g. ['ctrl', 'alt', 'del'] or ['alt', 'tab'] |

### `gui_set_clipboard`
**Description**: Copy text onto the clipboard so it can be pasted into the virtual machine.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `text` | `string` | ✅ Yes | Text string to place on the clipboard |

### `gui_set_resolution`
**Description**: Set the virtual display resolution for the virtual machine (e.g. 1920x1080, 1280x720).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `width` | `integer` | ✅ Yes | Width in pixels (e.g. 1920, 1280, 1024) |
| `height` | `integer` | ✅ Yes | Height in pixels (e.g. 1080, 720, 768) |

### `gui_set_window_mode`
**Description**: Toggle VMware Workstation between 'fullscreen' and 'windowed' display modes.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `mode` | `string` | ❌ No | Display mode: 'fullscreen' or 'windowed' |

### `gui_type_text`
**Description**: Type a sequence of characters or text directly into the virtual machine display.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `text` | `string` | ✅ Yes | Text string to type into the VM |
| `backend` | `string` | ❌ No | Backend: 'auto', 'mks' (hypervisor HID), or 'tools' |

---

## Virtual Networking & Port Forwarding (8 Tools)

### `net_add_port_forwarding`
**Description**: Add a TCP or UDP inbound port forwarding rule to VMware NAT (vmnetnat.conf).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `protocol` | `string` | ✅ Yes | Network protocol: 'tcp' or 'udp' |
| `host_port` | `integer` | ✅ Yes | Inbound port on the Windows host (1-65535) |
| `guest_ip` | `string` | ✅ Yes | Destination guest VM IP address |
| `guest_port` | `integer` | ✅ Yes | Destination port inside guest VM (1-65535) |
| `description` | `any` | ❌ No | Optional rule description or service label |
| `dry_run` | `boolean` | ❌ No | Preview configuration change without modifying disk |

### `net_list_dhcp_leases`
**Description**: Query active and recorded DHCP leases from the VMware DHCP server (VMnetDHCP), correlating IPs, MACs, and client hostnames.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `active_only` | `boolean` | ❌ No | Only return currently unexpired leases |

### `net_list_port_forwarding`
**Description**: Inspect inbound NAT port forwarding rules configured in vmnetnat.conf (mapping host ports to guest VM IP:port).

*This tool accepts no parameters.*

### `net_list_vmnets`
**Description**: Discover all VMware virtual networks (VMnet0 to VMnet19), topologies (bridged, host_only, nat), subnets, DHCP settings, and host adapters.

*This tool accepts no parameters.*

### `net_remove_port_forwarding`
**Description**: Remove an inbound NAT port forwarding rule from vmnetnat.conf by protocol and host port.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `protocol` | `string` | ✅ Yes | Network protocol: 'tcp' or 'udp' |
| `host_port` | `integer` | ✅ Yes | Inbound host port to remove |
| `dry_run` | `boolean` | ❌ No | Preview removal without modifying disk |

### `net_test_connectivity`
**Description**: Test network reachability from host to target IP via ICMP echo ping and TCP service port probing.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `target_ip` | `string` | ✅ Yes | Target IPv4 address to test |
| `ports` | `any` | ❌ No | Optional TCP ports to probe (default: [22, 80, 443, 5985]) |
| `timeout_sec` | `number` | ❌ No | Probe timeout in seconds |

### `net_test_vm_connectivity`
**Description**: Resolve a virtual machine's MAC address from its VMX, look up its assigned IP, and run reachability tests.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `ports` | `any` | ❌ No | Optional TCP ports to probe (e.g. [22, 5985]) |

### `net_troubleshoot`
**Description**: Run deep diagnostic analysis across VMware networking services, host adapters, DHCP status, and NAT configuration.

*This tool accepts no parameters.*

---

## Storage & Virtual Disk Management (9 Tools)

### `storage_check_disk`
**Description**: Execute consistency and chain validation checks on a virtual disk using vmware-vdiskmanager -R and -e.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `disk_path` | `string` | ✅ Yes | Path to .vmdk file |

### `storage_convert_disk`
**Description**: Convert virtual disk storage format (e.g. split sparse to monolithic, or thin to preallocated) via vmware-vdiskmanager.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `source_vmdk` | `string` | ✅ Yes | Source .vmdk file path |
| `dest_vmdk` | `string` | ✅ Yes | Destination converted .vmdk file path |
| `dest_type` | `string` | ❌ No | Target disk type: '0' (monolithic growable), '1' (split growable), '2' (preallocated) |
| `dry_run` | `boolean` | ❌ No | Preview conversion command without modifying disk |

### `storage_create_disk`
**Description**: Create a new virtual disk (.vmdk) using vmware-vdiskmanager (supports growable, split, and preallocated formats).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `disk_path` | `string` | ✅ Yes | Destination .vmdk file path |
| `size_gb` | `integer` | ✅ Yes | Disk capacity in Gigabytes (1-8192) |
| `adapter_type` | `string` | ❌ No | Adapter type: 'lsilogic', 'buslogic', 'ide', 'nvme', 'sata' |
| `disk_type` | `string` | ❌ No | Disk type: '0' (single growable), '1' (split growable), '2' (preallocated), etc. |
| `dry_run` | `boolean` | ❌ No | Preview disk creation command without writing to disk |

### `storage_discover_disks`
**Description**: Scan a folder for VMware Virtual Disks (.vmdk), parsing capacities, formats, and filtering extent slices.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `directory_path` | `string` | ✅ Yes | Directory path to scan for virtual disks |
| `recursive` | `boolean` | ❌ No | Scan subdirectories recursively |

### `storage_discover_isos`
**Description**: Search common host folders for ISO images and correlate which virtual machines currently mount each image.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `search_paths` | `any` | ❌ No | Optional custom directories to search for ISOs |
| `recursive` | `boolean` | ❌ No | Scan directories recursively |

### `storage_expand_disk`
**Description**: Expand an existing virtual disk (.vmdk) to a larger capacity with snapshot dependency safety validation.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `disk_path` | `string` | ✅ Yes | Target .vmdk file path to expand |
| `new_size_gb` | `integer` | ✅ Yes | New target capacity in Gigabytes (must exceed current capacity) |
| `dry_run` | `boolean` | ❌ No | Preview expansion without modifying disk |

### `storage_inspect_iso`
**Description**: Inspect an ISO image file's validity, size in MB/GB, and check ISO 9660 volume descriptors.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `iso_path` | `string` | ✅ Yes | Path to ISO image file |

### `storage_inspect_vmdk`
**Description**: Inspect complete VMDK descriptor details (CID, parentCID, extents, storage format, capacity, geometry, and adapter type).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `vmdk_path` | `string` | ✅ Yes | Path to .vmdk file or descriptor |

### `storage_validate_chain`
**Description**: Inspect and validate a snapshot delta disk dependency chain (verifying CID -> parentCID linkages and detecting broken links).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `leaf_vmdk` | `string` | ✅ Yes | Active or snapshot delta .vmdk file path |

---

## Automated OS Installation (2 Tools)

### `install_automated_os`
**Description**: Execute end-to-end unattended virtual machine installation pipeline (provisions VM, synthesizes unattended floppy, attaches ISO, and boots).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `vm_name` | `string` | ✅ Yes | Virtual machine display and folder name |
| `distro` | `string` | ✅ Yes | Target distribution: 'ubuntu', 'debian', 'fedora', 'cachyos', 'arch', 'windows11', 'windows_server' |
| `iso_path` | `string` | ✅ Yes | Path to installer ISO image |
| `cpus` | `integer` | ❌ No | Virtual CPU count |
| `cores_per_socket` | `integer` | ❌ No | Cores per virtual socket |
| `memory_mb` | `integer` | ❌ No | Virtual RAM in Megabytes |
| `disk_size_gb` | `integer` | ❌ No | Virtual disk capacity in Gigabytes |
| `network_type` | `string` | ❌ No | Virtual network mode: 'nat', 'bridged', 'hostonly' |
| `firmware` | `string` | ❌ No | Boot firmware: 'uefi' or 'bios' |
| `secure_boot` | `boolean` | ❌ No | Enable UEFI Secure Boot |
| `username` | `string` | ❌ No | Primary administrator username |
| `password` | `string` | ❌ No | Primary administrator password |
| `hostname` | `any` | ❌ No | System hostname (default: vm_name) |
| `dry_run` | `boolean` | ❌ No | Preview entire installation execution plan without executing |

### `install_generate_unattended_config`
**Description**: Generate distribution-specific unattended installation files (autounattend.xml, preseed.cfg, ks.cfg, or cloud-init user-data).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `distro` | `string` | ✅ Yes | Target distribution: 'ubuntu', 'debian', 'fedora', 'cachyos', 'arch', 'windows11', 'windows_server' |
| `username` | `string` | ❌ No | Administrator username |
| `password` | `string` | ❌ No | Administrator password |
| `hostname` | `string` | ❌ No | System hostname |
| `timezone` | `string` | ❌ No | System timezone |
| `output_file` | `any` | ❌ No | Optional path to write virtual floppy (.flp) image |

---

## Autonomous Workflow Templates (5 Tools)

### `workflow_clone_and_reconfigure`
**Description**: Autonomous workflow: Clones an existing VM (full or linked) and applies hardware reconfigurations with postcondition verification.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `source_identifier` | `string` | ✅ Yes | Source VM display name, UUID, or .vmx path |
| `new_vm_name` | `string` | ✅ Yes | Name for new cloned virtual machine |
| `clone_type` | `string` | ❌ No | Clone mode: 'full' or 'linked' |
| `new_cpus` | `any` | ❌ No | Optional new vCPU count |
| `new_memory_mb` | `any` | ❌ No | Optional new RAM in Megabytes |
| `new_network_type` | `any` | ❌ No | Optional new network mode: 'nat', 'bridged', 'hostonly' |

### `workflow_install_guest_software`
**Description**: Autonomous workflow: Detects guest package manager (apt, dnf, pacman, winget) and installs packages with verification.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `packages` | `array` | ✅ Yes | List of package names to install (e.g. ['nginx', 'curl', 'git']) |

### `workflow_recover_failed_install`
**Description**: Autonomous workflow: Detects interrupted or failed VM installations, purges stale locks, and resets installer media.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `workflow_run_in_guest_and_collect`
**Description**: Autonomous workflow: Powers on VM, executes command inside guest OS, and transfers generated output file back to host.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `command` | `string` | ✅ Yes | Command to execute inside guest |
| `guest_file_path` | `string` | ✅ Yes | Path to output file generated inside guest (e.g. /tmp/report.json) |
| `host_destination_path` | `string` | ✅ Yes | Destination file path on host |
| `args` | `any` | ❌ No | Optional command arguments |

### `workflow_safe_guest_mutate`
**Description**: Autonomous workflow: Creates a pre-mutation safety snapshot, runs in-guest commands, and reverts snapshot on failure.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `mutation_name` | `string` | ✅ Yes | Descriptive name for the operation (e.g. 'kernel_update', 'config_edit') |
| `command` | `string` | ✅ Yes | Command or script to execute inside guest |
| `args` | `any` | ❌ No | Optional command arguments |
| `rollback_on_failure` | `boolean` | ❌ No | Automatically revert to snapshot if command exits non-zero |

---

## Deep Diagnostics & Log Analysis (5 Tools)

### `diagnose_full_vm_report`
**Description**: Generate a complete multi-subsystem diagnostic audit of a virtual machine (combines VMX, hardware, storage chains, network, and logs).

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `diagnose_host_virtualization`
**Description**: Audit host platform virtualization health: Hyper-V/WHP coexistence, VMware services, and disk capacity on storage drives.

*This tool accepts no parameters.*

### `diagnose_inspect_vm_folder`
**Description**: Inspect a VM directory on host disk, explaining every file's role, measuring disk footprints, and finding stale locks.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

### `diagnose_vm_logs`
**Description**: Analyze vmware.log / mksSandbox.log for hypervisor crashes, WHP coexistence, storage locks, and failure patterns.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |
| `max_lines` | `integer` | ❌ No | Maximum recent log lines to audit |

### `diagnose_vm_network`
**Description**: Diagnose why a virtual machine cannot access the network or internet, performing root-cause analysis across VMX, services, and DHCP.

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | ✅ Yes | VM display name, UUID, or .vmx path |

---
