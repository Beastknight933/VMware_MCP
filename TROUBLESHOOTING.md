# Universal VMware Workstation MCP - Troubleshooting Guide

This guide provides practical diagnoses, root causes, and remediation procedures for common operational issues encountered when running the **Universal VMware Workstation MCP Server** on Windows hosts with VMware Workstation Pro 25H2.

---

## 1. Hyper-V & Windows Hypervisor Platform (WHP) Coexistence

### Symptom
- Slow virtual machine performance or guest CPU throttling.
- Error in `vmware.log`: `MonitorMode: ULM` or `Failed to enter monitor mode`.
- Warning from `diagnose_host_virtualization`: `Hyper-V / WHP active on host; VMware running in user-level mode (ULM)`.

### Root Cause
On Windows 10 and 11, features like **Virtualization-Based Security (VBS)**, **Memory Integrity (HVCI)**, and **WSL2** run Windows on top of the Microsoft Hyper-V hypervisor. When Hyper-V is loaded, VMware Workstation 25H2 automatically runs in **ULM (User-Level Monitor)** mode using the Windows Hypervisor Platform (WHP) API rather than native bare-metal hardware VT-x/AMD-V.

### Diagnostic Tool
```json
// Call diagnose_host_virtualization
{}
```
Inspect `whp_detected`, `hyperv_active`, and `recommendations` in the structured response.

### Remediation
1. **To optimize ULM performance with WHP (Recommended for coexistence with WSL2/VBS)**:
   - Ensure "Windows Hypervisor Platform" is enabled:
     ```powershell
     Enable-WindowsOptionalFeature -Online -FeatureName HypervisorPlatform
     ```
   - In the VM settings (`hw_set_cpu`):
     Ensure nested VT-x (`vhv_enabled`) is disabled unless explicitly supported by your CPU under WHP.

2. **To restore raw bare-metal hypervisor mode (VMM)**:
   - If maximum bare-metal CPU performance or nested hardware virtualization is required and WSL2/VBS is not needed:
     ```powershell
     bcdedit /set hypervisorlaunchtype off
     ```
   - Reboot the host machine. (To re-enable Hyper-V later: `bcdedit /set hypervisorlaunchtype auto`).

---

## 2. Virtual Machine Lock Collisions (`.lck` Directories)

### Symptom
- Tool error: `ERR_VM_LOCKED`
- Message: `Virtual machine is busy or locked: <name>.vmx.lck`
- Power-on, cloning, or deletion rejected.

### Root Cause
VMware Workstation uses `.lck` directories containing lock files (e.g., `M12345.lck`) to prevent multiple processes from simultaneously modifying virtual disk images or configuration states. If a VM crashed, the host lost power, or a background worker was killed abruptly, stale lock files remain on disk.

### Diagnostic Tool
```json
// Call vm_get_state
{
  "identifier": "Ubuntu 64-bit"
}
```
Check `lock_info`:
- `is_locked`: `true`
- `is_stale`: `true` (indicates the process that owned the lock is no longer running on the host)
- `active_processes`: List of holding PIDs.

### Remediation
1. If `is_stale` is `true`:
   - Safely remove the stale `.lck` directory using PowerShell:
     ```powershell
     Remove-Item -Recurse -Force "C:\Virtual Machines\MyVM\MyVM.vmx.lck"
     ```
2. If `active_processes` contains live PIDs:
   - An instance of `vmware.exe` or `vmware-vmx.exe` is currently running that VM. Power off gracefully with `vm_power_off` or terminate the specific PID before manipulating the files.

---

## 3. In-Guest Tools Communication Failures

### Symptom
- `guest_exec` or `guest_copy_to` fails with timeout or `ERR_GUEST_NOT_READY`.
- `guest_tools_status` reports `running: false`.

### Root Cause
VMware Tools (`open-vm-tools` on Linux or `VMware Tools` on Windows) is not installed, not started, or crashed inside the guest OS.

### Diagnostic Tool
```json
// Call guest_check_readiness
{
  "identifier": "Ubuntu 64-bit"
}
```

### Remediation
1. **Linux Guests**:
   - Verify that `open-vm-tools` is installed and active inside the guest:
     ```bash
     sudo systemctl status vmtoolsd
     sudo systemctl restart vmtoolsd
     ```
   - For Arch Linux / CachyOS:
     ```bash
     sudo pacman -S --noconfirm open-vm-tools
     sudo systemctl enable --now vmtoolsd
     ```
2. **Windows Guests**:
   - Check service status:
     ```powershell
     Get-Service "VMTools"
     ```
   - Mount VMware Tools installer ISO via `hw_attach_iso` using the bundled tools ISO (`C:\Program Files (x86)\VMware\VMware Workstation\windows.iso`) and run setup.

---

## 4. Virtual Networking & DHCP Leases

### Symptom
- `guest_get_ip_address` returns no IP or `127.0.0.1`.
- Guest cannot reach the external internet or host network.

### Root Cause
- The `VMnetDHCP` or `VMnetNAT` Windows services are stopped.
- The virtual network adapter is disconnected (`ethernet0.startConnected = "FALSE"`).
- Virtual adapter configuration is set to an unassigned custom VMnet.

### Diagnostic Tools
```json
// 1. Troubleshoot entire network subsystem
// Tool: net_troubleshoot
{}

// 2. Inspect active DHCP leases
// Tool: net_list_dhcp_leases
{}
```

### Remediation
1. Restart VMware networking services:
   ```powershell
   net stop VMnetDHCP && net start VMnetDHCP
   net stop "VMware NAT Service" && net start "VMware NAT Service"
   ```
2. Verify adapter connection state via `hw_list_network_adapters` and ensure `start_connected=True`.

---

## 5. Security & Permission Errors

### Symptom: `ERR_READ_ONLY_MODE`
- **Cause**: Server is running with `VMWARE_MCP_READ_ONLY_MODE=true`.
- **Fix**: Set `VMWARE_MCP_READ_ONLY_MODE=false` in your MCP client environment configuration or call tools with `dry_run=True` to inspect changes without applying them.

### Symptom: `ERR_CONFIRMATION_REQUIRED`
- **Cause**: Destructive tool called without confirmation.
- **Fix**: Pass `confirm_destruction=True` and `target_name_match="<VM name>"` when calling `vm_delete` or `vm_snapshot_delete`.

### Symptom: `ERR_PATH_TRAVERSAL`
- **Cause**: Path containment is enabled (`VMWARE_MCP_ENFORCE_PATH_CONTAINMENT=true`) and the target path falls outside `VMWARE_MCP_ALLOWED_ROOTS`.
- **Fix**: Add the path to `VMWARE_MCP_ALLOWED_ROOTS` (e.g. `C:\Virtual Machines;D:\VMs;E:\Data`).
