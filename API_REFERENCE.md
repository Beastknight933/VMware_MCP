# MCP API REFERENCE: UNIVERSAL VMWARE WORKSTATION SERVER

This document provides the formal Model Context Protocol (MCP) tool, resource, and prompt specifications for the **Universal VMware Workstation MCP Server**. All interfaces are defined strictly in accordance with standard JSON Schema.

---

## 1. Tool Groups Overview

To maintain optimal context utilization and avoid LLM hallucination, the server organizes capabilities into 10 cohesive tool domains:

| Group | Tools Included | Primary Purpose |
| :--- | :--- | :--- |
| **1. Lifecycle** | `vm_list`, `vm_get_info`, `vm_power_on`, `vm_power_off`, `vm_restart`, `vm_suspend`, `vm_pause` | Power and execution state control |
| **2. Provisioning** | `vm_create`, `vm_clone`, `vm_delete`, `vm_register`, `vm_unregister` | VM lifecycle, cloning, and cataloging |
| **3. Configuration** | `vm_get_config`, `vm_set_config`, `vm_set_hardware`, `vm_attach_iso` | Safe VMX parameters and hardware topology |
| **4. Storage (VMDK)** | `vmdk_create`, `vmdk_expand`, `vmdk_convert`, `vmdk_repair`, `vmdk_check_chain` | Low-level disk manipulation and health |
| **5. Snapshots** | `snapshot_list`, `snapshot_take`, `snapshot_revert`, `snapshot_delete` | Point-in-time state branch management |
| **6. Networking** | `network_list`, `network_get_leases`, `network_set_port_forward`, `network_delete_port_forward`, `network_set_static_dhcp` | DHCP, NAT, leases, and port forwarding |
| **7. Guest Operations** | `guest_run_command`, `guest_run_script`, `guest_copy_to_guest`, `guest_copy_from_guest`, `guest_list_processes`, `guest_kill_process` | In-guest execution via VMware Tools |
| **8. GUI & MKS** | `mks_capture_screenshot`, `mks_send_keys`, `mks_enable_vnc` | Headless screen capture and HID keyboard input |
| **9. Diagnostics** | `diag_inspect_locks`, `diag_clean_stale_locks`, `diag_parse_log`, `diag_convert_core_dump`, `diag_host_health` | Hypervisor forensics, lockfiles, and crashes |
| **10. Workflows** | `workflow_provision_linux`, `workflow_safe_snapshot`, `workflow_clean_teardown` | Composite multi-step high-level automations |

---

## 2. Tool Specifications

### Group 1: VM Lifecycle & Power Management

#### `vm_list`
Lists all known virtual machines on the host, combining active running processes with the registered inventory.
- **Parameters**:
  - `include_offline` (boolean, optional, default: `true`): Include registered powered-off VMs.
- **Output Schema**:
  ```json
  {
    "type": "object",
    "properties": {
      "vms": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "name": { "type": "string" },
            "vmx_path": { "type": "string" },
            "power_state": { "type": "string", "enum": ["on", "off", "suspended", "paused", "unknown"] },
            "ip_address": { "type": "string" },
            "guest_os": { "type": "string" }
          },
          "required": ["name", "vmx_path", "power_state"]
        }
      }
    }
  }
  ```

#### `vm_power_on`
Powers on a virtual machine.
- **Parameters**:
  - `vmx_path` (string, required): Full absolute path to target `.vmx` file.
  - `headless` (boolean, optional, default: `true`): Run headlessly without launching the GUI window.
- **Return Example**:
  ```json
  {
    "success": true,
    "vmx_path": "C:\\Virtual Machines\\Ubuntu\\Ubuntu.vmx",
    "previous_state": "off",
    "current_state": "on",
    "verified": true,
    "execution_time_ms": 1420
  }
  ```

#### `vm_power_off`
Stops an active virtual machine.
- **Parameters**:
  - `vmx_path` (string, required): Full path to target `.vmx` file.
  - `mode` (string, optional, enum: `["soft", "hard"]`, default: `"soft"`): Graceful guest shutdown (`soft`) vs immediate power cut (`hard`).
  - `timeout_sec` (integer, optional, default: `60`): Seconds to wait for soft shutdown before failing or escalating.
- **Return Example**:
  ```json
  {
    "success": true,
    "vmx_path": "C:\\Virtual Machines\\Ubuntu\\Ubuntu.vmx",
    "mode": "soft",
    "current_state": "off",
    "verified": true
  }
  ```

---

### Group 2: VM Provisioning & Inventory

#### `vm_create`
Provisions a new virtual machine from scratch using native hardware version 22 template structures.
- **Parameters**:
  - `name` (string, required): Virtual machine display name.
  - `target_dir` (string, required): Host folder path where VM files will reside.
  - `guest_os` (string, required): Guest identifier (e.g. `ubuntu-64`, `other6xlinux-64`, `windows11-64`).
  - `vcpus` (integer, optional, default: `2`): Number of virtual CPUs.
  - `memory_mb` (integer, optional, default: `4096`): Memory size in megabytes.
  - `disk_size_gb` (integer, optional, default: `40`): Primary virtual disk capacity in GB.
  - `firmware` (string, optional, enum: `["efi", "bios"]`, default: `"efi"`): Boot firmware.
- **Return Example**:
  ```json
  {
    "success": true,
    "vmx_path": "C:\\Virtual Machines\\DevBox\\DevBox.vmx",
    "vmdk_path": "C:\\Virtual Machines\\DevBox\\DevBox.vmdk",
    "hardware_version": "22",
    "registered_in_gui": true
  }
  ```

#### `vm_clone`
Creates a full or linked clone of an existing virtual machine.
- **Parameters**:
  - `source_vmx` (string, required): Source `.vmx` path.
  - `dest_vmx` (string, required): Destination `.vmx` path.
  - `clone_type` (string, required, enum: `["full", "linked"]`): Clone type.
  - `snapshot_name` (string, optional): Required if `clone_type` is `linked`.
  - `clone_name` (string, optional): Display name for the cloned VM.

---

### Group 3: Configuration & Hardware Management

#### `vm_get_config`
Retrieves hardware configuration and VMX properties.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `keys` (array of strings, optional): Specific keys to query. If omitted, returns core topology (CPU, RAM, Disks, NICs, Display).

#### `vm_set_config`
Safely adds or modifies key-value configuration parameters using `dictTool.exe`.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `entries` (object, required): Map of key-value pairs (e.g. `{"memsize": "8192", "mks.enable3d": "TRUE"}`).
- **Safety Rule**: Verified against running status; rejects direct edits if VM is actively running unless key is hot-add compatible.

#### `vm_attach_iso`
Mounts an ISO image to a virtual CD/DVD-ROM drive.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `iso_path` (string, required): Absolute host path to `.iso` image.
  - `device_node` (string, optional, default: `"sata0:1"`): Virtual bus device node.

---

### Group 4: Virtual Storage & VMDK Operations

#### `vmdk_create`
Creates a standalone virtual disk file.
- **Parameters**:
  - `vmdk_path` (string, required): Destination `.vmdk` path.
  - `size` (string, required): Size with unit (e.g. `40GB`, `2000MB`).
  - `adapter` (string, optional, enum: `["lsilogic", "ide", "buslogic", "nvme"]`, default: `"lsilogic"`).
  - `disk_type` (integer, optional, enum: `[0, 1, 2, 3]`, default: `0`): `0` = single growable, `1` = split 2GB growable, `2` = preallocated flat.

#### `vmdk_expand`
Expands a virtual disk to a larger capacity.
- **Parameters**:
  - `vmdk_path` (string, required): Target `.vmdk` path.
  - `new_capacity` (string, required): Target size (e.g. `100GB`).

---

### Group 5: Snapshot Management

#### `snapshot_list`
Lists the complete snapshot hierarchy for a virtual machine.
- **Parameters**:
  - `vmx_path` (string, required): Target `.vmx` file.
- **Output Schema**:
  ```json
  {
    "type": "object",
    "properties": {
      "snapshots": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "name": { "type": "string" },
            "description": { "type": "string" },
            "is_current": { "type": "boolean" },
            "timestamp": { "type": "string" }
          },
          "required": ["name"]
        }
      }
    }
  }
  ```

#### `snapshot_take`
Creates a point-in-time snapshot.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `name` (string, required): Snapshot name (no forward slashes).
  - `description` (string, optional): Descriptive note.

#### `snapshot_revert`
Reverts VM state to a specified snapshot.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `name` (string, required): Snapshot name.

---

### Group 6: Networking & DHCP

#### `network_get_leases`
Parses the host DHCP leases file (`vmnetdhcp.leases`) to retrieve active IP assignments, MAC addresses, and hostnames.
- **Parameters**:
  - `vmnet` (string, optional, default: `"vmnet8"`): Target virtual network segment.
- **Output Schema**:
  ```json
  {
    "type": "object",
    "properties": {
      "leases": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "ip_address": { "type": "string" },
            "mac_address": { "type": "string" },
            "hostname": { "type": "string" },
            "lease_start": { "type": "string" },
            "lease_end": { "type": "string" },
            "is_active": { "type": "boolean" }
          },
          "required": ["ip_address", "mac_address"]
        }
      }
    }
  }
  ```

#### `network_set_port_forward`
Configures a NAT port forwarding rule on the host.
- **Parameters**:
  - `vmnet` (string, optional, default: `"vmnet8"`): Virtual switch.
  - `protocol` (string, required, enum: `["tcp", "udp"]`): Protocol.
  - `host_port` (integer, required): Port on the Windows host.
  - `guest_ip` (string, required): IP address of the guest machine.
  - `guest_port` (integer, required): Target port on the guest machine.
  - `description` (string, optional): Rule description.

---

### Group 7: Guest Operations (VMware Tools)

#### `guest_run_command`
Executes an executable inside the guest operating system.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `guest_username` (string, required): User account inside guest.
  - `guest_password` (string, required): Password inside guest.
  - `program_path` (string, required): Absolute binary path in guest (e.g. `/usr/bin/uptime`).
  - `args` (string, optional): Arguments string.
  - `wait` (boolean, optional, default: `true`): Wait for process completion.

#### `guest_run_script`
Runs an inline bash, sh, cmd, or PowerShell script inside the guest.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `guest_username` (string, required): Guest user account.
  - `guest_password` (string, required): Guest password.
  - `interpreter` (string, optional, default: `"/bin/bash"`): Path to interpreter in guest.
  - `script_text` (string, required): Script body to execute.
- **Return Example**:
  ```json
  {
    "success": true,
    "exit_code": 0,
    "stdout": "Linux cachyos-box 6.13.0-cachyos #1 SMP PREEMPT_DYNAMIC x86_64\n",
    "stderr": ""
  }
  ```

---

### Group 8: Screen Capture & MKS GUI Engine

#### `mks_capture_screenshot`
Captures a high-resolution PNG screenshot directly from the hypervisor MKS framebuffer.
- **Parameters**:
  - `vmx_path` (string, required): Target `.vmx` file.
  - `output_path` (string, optional): File path to save PNG on host. If omitted, returns image directly as base64 payload.
- **Advantage**: Bypasses guest OS, operates headlessly, and requires **zero guest credentials or VMware Tools**.

#### `mks_send_keys`
Injects virtual keystrokes into the virtual hardware keyboard buffer.
- **Parameters**:
  - `vmx_path` (string, required): Target `.vmx` file.
  - `sequence` (string, required): Keystroke sequence (e.g. `"<Enter>"`, `"boot<Enter>"`).

---

### Group 9: Diagnostics & Forensics

#### `diag_inspect_locks`
Scans a VM directory for `.lck` lock files and determines if the locking process is dead or alive.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.

#### `diag_clean_stale_locks`
Safely purges abandoned `.lck` directories left behind after host power failures or crashes.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `force` (boolean, optional, default: `false`): Must be set to true to confirm removal after verifying no active `vmware-vmx.exe` process owns the lock.

#### `diag_parse_log`
Parses the most recent `vmware.log` to extract hypervisor panics, BIOS errors, device dropouts, and WHP conflicts.
- **Parameters**:
  - `vmx_path` (string, required): Path to `.vmx` file.
  - `severity` (string, optional, enum: `["all", "warning", "error", "panic"]`, default: `"error"`): Filtering level.

---

### Group 10: Composite Workflows

#### `workflow_provision_linux`
Executes an end-to-end automated deployment of a Linux VM:
1. Creates directory and VMX (HW version 22).
2. Creates virtual disk (VMDK).
3. Author cloud-init user-data and meta-data into an ISO via bundled `mkisofs.exe`.
4. Attaches base OS install ISO and cloud-init ISO.
5. Powers on VM headlessly.
6. Polls host DHCP leases (`vmnetdhcp.leases`) until guest IP is assigned.
7. Verifies network connectivity.

- **Parameters**:
  - `vm_name` (string, required): Name for the new VM.
  - `install_dir` (string, required): Host folder path.
  - `base_iso_path` (string, required): Path to Linux ISO (e.g. CachyOS, Ubuntu, Arch).
  - `cloud_init_user_data` (string, optional): Cloud-init configuration.
  - `vcpus` (integer, optional, default: `4`): vCPUs.
  - `memory_mb` (integer, optional, default: `8192`): RAM in MB.
  - `disk_gb` (integer, optional, default: `60`): Disk size in GB.

---

## 3. MCP Resources

The server exposes read-only real-time context resources that agents can query directly without invoking tools:

1. `vmware://inventory`: Current host VM inventory, power status, and registered paths.
2. `vmware://leases`: Real-time active DHCP lease table from `vmnetdhcp.leases`.
3. `vmware://networks`: Available virtual network adapters, subnets, and NAT configurations.
4. `vmware://host/status`: VMware Workstation version, installed services, Hyper-V/WHP status.

---

## 4. MCP Prompts

The server provides structured prompts to guide LLMs through complex virtualization tasks:

1. `troubleshoot_vm_boot`: Automated diagnostic protocol to inspect lockfiles, parse `vmware.log`, capture an MKS screen, and identify why a VM won't boot.
2. `provision_developer_workstation`: Step-by-step assistant for provisioning and configuring a custom Linux development environment with shared folders, SSH access, and performance tuning.
