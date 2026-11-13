# CAPABILITY MATRIX: VMWARE WORKSTATION PRO 25H2

This document provides an exhaustive, empirically verified capability matrix for every hypervisor and guest operation on VMware Workstation Pro 25H2 on a Windows host.

---

## 1. Classification Taxonomies

Every operation is classified by its primary underlying execution mechanism:

- **Class A**: Official REST API (`vmrest.exe`)
- **Class B**: Official Command-Line Interface (`vmrun.exe`, `vmcli.exe`, `vmware-vdiskmanager.exe`, `dictTool.exe`, `vmss2core.exe`, `mkisofs.exe`)
- **Class C**: Configuration File Operation (Direct manipulation or via `dictTool.exe` on `.vmx`, `inventory.vmls`, `preferences.ini`, `vmnetnat.conf`, `vmnetdhcp.conf`)
- **Class D**: VMware Tools Guest Operation (In-guest execution requiring active `vmtoolsd` and authentication)
- **Class E**: Windows Host Operation (Windows Services, Host Process Management, Registry, Host Networking, Named Pipes)
- **Class F**: GUI Automation (Win32 Window API, MKS Virtual Keyboard/Mouse Injection, VNC RFB Protocol)
- **Class G**: Unsupported / Experimental / Requiring Investigation

---

## 2. Comprehensive Capability Matrix

| # | Operation Name | Supported? | Class | Exact Interface / Tool / Endpoint | Required Parameters | Required Privileges | VM State Needed | Known Limitations & Edge Cases | Verification Mechanism |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **I. INVENTORY & DISCOVERY** | | | | | | | | | |
| 1 | List Running VMs | Yes | B | `vmrun.exe -T ws list` | None | Standard User | Any | Only reports currently powered-on VMs. | Exit code 0, non-empty regex match. |
| 2 | Query Host Inventory | Yes | C / B | `inventory.vmls` / `dictTool.exe` | Path to `inventory.vmls` | Standard User | Any | Reflects VMs registered in the GUI library. | Parse `vmlist<N>.config` and test path existence. |
| 3 | List Registered REST VMs | Yes | A | `GET /vms` | None | HTTP Basic Auth | Any | Only lists VMs registered with the running `vmrest` instance. | HTTP 200 JSON array. |
| 4 | Register VM in GUI | Yes | C / B | `dictTool.exe add inventory.vmls` | Target `.vmx` path, Display Name | Standard User | Powered Off | GUI must reload inventory or restart to reflect. | `dictTool.exe query` check. |
| 5 | Register VM in REST | Yes | A | `POST /vms/registration` | Body: `{ "path": "<vmx_path>" }` | HTTP Basic Auth | Any | Generates an internal VM ID. | HTTP 201 Created with VM ID. |
| 6 | Unregister VM | Yes | C / A | `dictTool.exe remove inventory.vmls` or `DELETE /vms/{id}` | Target `.vmx` or VM ID | Standard User | Powered Off | Does not delete files from disk; only removes index entry. | Re-query inventory. |
| **II. VM LIFECYCLE & POWER** | | | | | | | | | |
| 7 | Power On VM (Headless) | Yes | B | `vmrun.exe -T ws start "<vmx>" nogui` or `vmcli.exe "<vmx>" Power Start` | Path to `.vmx` | Standard User | Powered Off / Suspended | Must not have active `.lck` locks. | `vmcli Power query` -> `PowerState: on`. |
| 8 | Power On VM (GUI) | Yes | B | `vmrun.exe -T ws start "<vmx>" gui` or `vmware.exe -x "<vmx>"` | Path to `.vmx` | Standard User | Powered Off / Suspended | Launches desktop GUI window. | Check process `vmware-vmx.exe` exists. |
| 9 | Soft Graceful Shutdown | Yes | B / A | `vmrun.exe -T ws stop "<vmx>" soft` or `PUT /vms/{id}/power` (`shutdown`) | Path to `.vmx` or VM ID | Standard User | Running | Requires VMware Tools installed and responsive. | Poll power state until `off`. |
| 10 | Hard Force Power Off | Yes | B / A | `vmrun.exe -T ws stop "<vmx>" hard` or `PUT /vms/{id}/power` (`off`) | Path to `.vmx` or VM ID | Standard User | Running | Risk of filesystem corruption in guest. | `vmcli Power query` -> `PowerState: off`. |
| 11 | Soft Graceful Reboot | Yes | B | `vmrun.exe -T ws reset "<vmx>" soft` | Path to `.vmx` | Standard User | Running | Requires VMware Tools. | Monitor uptime or guest heartbeat. |
| 12 | Hard Force Reset | Yes | B / A | `vmrun.exe -T ws reset "<vmx>" hard` or `vmcli.exe "<vmx>" Power Reset` | Path to `.vmx` | Standard User | Running | Equivalent to physical reset switch. | `vmcli Power query` -> `isSoftReset: false`. |
| 13 | Suspend VM (Save State) | Yes | B / A | `vmrun.exe -T ws suspend "<vmx>" [soft\|hard]` | Path to `.vmx` | Standard User | Running | Generates `.vmss` state file on disk. | `vmcli Power query` -> `PowerState: suspended`. |
| 14 | Pause VM Execution | Yes | B / A | `vmrun.exe -T ws pause "<vmx>"` or `vmcli.exe "<vmx>" Power Pause` | Path to `.vmx` | Standard User | Running | Pauses vCPUs in memory without writing to disk. | `vmcli Power query` -> `PowerState: paused`. |
| 15 | Unpause VM Execution | Yes | B / A | `vmrun.exe -T ws unpause "<vmx>"` or `vmcli.exe "<vmx>" Power Unpause` | Path to `.vmx` | Standard User | Paused | Resumes vCPU clocks. | `vmcli Power query` -> `PowerState: on`. |
| 16 | Delete Entire VM | Yes | B / A | `vmrun.exe -T ws deleteVM "<vmx>"` or `DELETE /vms/{id}` | Path to `.vmx` or VM ID | Standard User | Powered Off | Irreversible deletion of `.vmx`, `.vmdk`, and logs. | Verify directory is deleted from disk. |
| **III. VM CREATION & CLONING** | | | | | | | | | |
| 17 | Create New VM | Yes | B | `vmcli.exe VM Create -n <name> -d <dir> -g <guest_type>` | Name, Destination Directory, Guest Type | Standard User | N/A | Creates baseline `.vmx` structure with HW version 22. | Confirm new `.vmx` exists and parses cleanly. |
| 18 | Full Clone VM | Yes | B / A | `vmrun.exe -T ws clone "<src>" "<dst>" full -cloneName=<name>` | Source VMX, Target VMX, Clone Name | Standard User | Powered Off / Snapshot | Copies complete virtual disk chain; takes time for large disks. | Target `.vmx` and `.vmdk` files created. |
| 19 | Linked Clone VM | Yes | B | `vmrun.exe -T ws clone "<src>" "<dst>" linked -snapshot="<snap>"` | Source VMX, Target VMX, Snapshot Name | Standard User | Powered Off / Snapshot | Requires a named snapshot base. Dependent on parent VM. | Inspect target `.vmdk` descriptor for parent CID. |
| 20 | Create VM Template | Yes | B | `vmcli.exe VMTemplate Create -p <vmtx> -n <name> <src_vmx>` | Destination `.vmtx`, Template Name, Source VMX | Standard User | Powered Off | Creates read-only `.vmtx` package. | Template file created. |
| 21 | Deploy VM Template | Yes | B | `vmcli.exe VMTemplate Deploy -p <vmtx>` | Path to `.vmtx` | Standard User | N/A | Deploys instance from template. | New VM `.vmx` directory generated. |
| **IV. HARDWARE CONFIGURATION & VMX** | | | | | | | | | |
| 22 | Query CPU/Memory Topology | Yes | B | `vmcli.exe "<vmx>" Chipset query` | Path to `.vmx` | Standard User | Any | Returns YAML structure with vCPU, cores, memory. | Structured YAML output. |
| 23 | Set vCPU Count | Yes | B / C | `vmcli.exe "<vmx>" Chipset SetVCpuCount <num>` | Path to `.vmx`, Count | Standard User | Powered Off | Must not exceed host physical logical cores. | `dictTool.exe query <vmx> numvcpus`. |
| 24 | Set Cores Per Socket | Yes | B / C | `vmcli.exe "<vmx>" Chipset SetCoresPerSocket <num>` | Path to `.vmx`, Cores | Standard User | Powered Off | Must divide total vCPU count evenly. | `dictTool.exe query <vmx> cpuid.coresPerSocket`. |
| 25 | Set RAM / Memory Size | Yes | B / A / C | `vmcli.exe "<vmx>" Chipset SetMemSize <MB>` | Path to `.vmx`, Size in MB | Standard User | Powered Off (Hot-add if running) | Hot-add requires `mem.hotadd = "TRUE"` in VMX. | `dictTool.exe query <vmx> memsize`. |
| 26 | Set Arbitrary VMX Parameter | Yes | B / C | `dictTool.exe set "<vmx>" KEY=VALUE` or `vmcli ConfigParams SetEntry` | Path to `.vmx`, Key, Value | Standard User | Powered Off | Running VMs will overwrite changes on shutdown. | `dictTool.exe query "<vmx>" KEY`. |
| 27 | Query Arbitrary VMX Parameter | Yes | B / C | `dictTool.exe query "<vmx>" KEY` | Path to `.vmx`, Key | Standard User | Any | Fast single key lookup. | Returns exact string value or exit code 1. |
| 28 | Enable / Disable 3D Acceleration | Yes | B / C | `vmcli.exe "<vmx>" MKS SetAccel3d [true\|false]` | Path to `.vmx`, Boolean | Standard User | Powered Off | May fail if host GPU driver does not support DirectX 11/12. | Check `mks.enable3d` in VMX. |
| 29 | Configure Serial Named Pipe | Yes | B / C | `dictTool.exe set "<vmx>" serial0.present="TRUE"` | Path to `.vmx`, Pipe name | Standard User | Powered Off | Required for headless serial console debugging. | Verify `serial0.fileName = "\\.\pipe\..."`. |
| 30 | Enable Firmware (UEFI vs BIOS) | Yes | C / B | `dictTool.exe set "<vmx>" firmware="efi"` | Path to `.vmx`, firmware string | Standard User | Powered Off | Cannot switch after OS is installed without breaking boot. | Check `firmware` key in VMX. |
| 31 | Enable Virtual TPM 2.0 | Yes | C / B | `dictTool.exe set "<vmx>" vtpm.present="TRUE"` | Path to `.vmx` | Standard User | Powered Off | Requires VM encryption or experimental key-less vTPM. | Check `vtpm.present` in VMX. |
| **V. VIRTUAL STORAGE & DISKS** | | | | | | | | | |
| 32 | Create New Virtual Disk (VMDK) | Yes | B | `vmware-vdiskmanager.exe -c -s <size> -a <adapter> -t <type> <path>` | Size, Adapter (`ide`/`lsilogic`/`nvme`), Type (0-4), Path | Standard User | N/A | Offline operation. | File exists and descriptor parses. |
| 33 | Expand Virtual Disk | Yes | B | `vmware-vdiskmanager.exe -x <size> "<vmdk>"` | Target size, Path to VMDK | Standard User | Powered Off | Does not expand filesystem inside guest OS (requires OS partition resize). | `vmware-vdiskmanager.exe` output check. |
| 34 | Defragment Virtual Disk | Yes | B | `vmware-vdiskmanager.exe -d "<vmdk>"` | Path to VMDK | Standard User | Powered Off | Only applicable to growable disks. | Exit code 0. |
| 35 | Shrink Virtual Disk | Yes | B | `vmware-vdiskmanager.exe -k "<vmdk>"` | Path to VMDK | Standard User | Powered Off | Free space must be zeroed inside guest first. | Disk file size reduced. |
| 36 | Convert Virtual Disk Type | Yes | B | `vmware-vdiskmanager.exe -r <src> -t <type> <dst>` | Source VMDK, Target Type (0-4), Destination VMDK | Standard User | Powered Off | Can de-split 2GB chunks into single monolithic file. | Target file exists and validates. |
| 37 | Check & Repair Sparse Disk | Yes | B | `vmware-vdiskmanager.exe -R "<vmdk>"` | Path to VMDK | Standard User | Powered Off | Detects descriptor and grain table corruption. | Exit code 0, status message. |
| 38 | Check Disk Chain Consistency | Yes | B | `vmware-vdiskmanager.exe -e "<vmdk>"` | Path to VMDK | Standard User | Powered Off | Verifies snapshot CIDs match parent CIDs. | Output indicates chain healthy. |
| 39 | Attach / Detach CD-ROM ISO | Yes | B / C | `dictTool.exe set "<vmx>" sata0:1.fileName="<iso>"` | Path to `.vmx`, ISO path, Controller:Unit | Standard User | Powered Off / Running (via vmrun) | Via `vmrun connectNamedDevice` if running. | `vmcli Disk query` CDROM status. |
| 40 | Add NVMe Controller & Port | Yes | B | `vmcli.exe "<vmx>" Nvme SetPresent true` | Path to `.vmx` | Standard User | Powered Off | Supported on HW version 14+. | `vmcli Nvme query`. |
| **VI. SNAPSHOT MANAGEMENT** | | | | | | | | | |
| 41 | List Snapshots | Yes | B | `vmrun.exe -T ws listSnapshots "<vmx>" showTree` | Path to `.vmx` | Standard User | Any | REST API (`vmrest`) completely lacks snapshot endpoints! | Parse output snapshot names. |
| 42 | Create Snapshot | Yes | B | `vmrun.exe -T ws snapshot "<vmx>" "<name>"` or `vmcli Snapshot Take` | Path to `.vmx`, Snapshot Name | Standard User | Any (Running or Off) | Forward slashes disallowed in snapshot names. | `vmrun listSnapshots` confirms name present. |
| 43 | Revert to Snapshot | Yes | B | `vmrun.exe -T ws revertToSnapshot "<vmx>" "<name>"` | Path to `.vmx`, Snapshot Name | Standard User | Any | Destroys all state since snapshot was taken. | Verify current VM state matches snapshot. |
| 44 | Delete Snapshot | Yes | B | `vmrun.exe -T ws deleteSnapshot "<vmx>" "<name>" andDeleteChildren` | Path to `.vmx`, Snapshot Name | Standard User | Any | Merges delta VMDK blocks back into parent. Can be slow. | Snapshot removed from snapshot tree. |
| **VII. NETWORKING & DHCP** | | | | | | | | | |
| 45 | Discover Guest IP (Active) | Yes | B / A | `vmrun.exe -T ws getGuestIPAddress "<vmx>" -wait` | Path to `.vmx` | Standard User | Running | Requires VMware Tools actively running in guest. | Returns valid IPv4 format. |
| 46 | Discover Guest IP (Passive) | Yes | C / E | Parse `vmnetdhcp.leases` + VMX MAC address | Path to `.vmx`, Host DHCP lease file | Standard User | Running | Works even when VMware Tools is absent or disabled! | MAC match yields active IP and hostname. |
| 47 | List Virtual Network Switches | Yes | A / B | `GET /vmnet` or `vmrun listHostNetworks` | None | Standard User | Any | Shows VMnet0 (Bridge), VMnet1 (HostOnly), VMnet8 (NAT). | Returns list of VMnet interfaces. |
| 48 | Add / Set Port Forwarding | Yes | A / B / C | `PUT /vmnet/{net}/portforward/{proto}/{port}` or `vmrun setPortForwarding` | VMnet, Protocol, Host Port, Guest IP, Guest Port | Admin (for config edit) / User (REST) | Any | Modifies `vmnetnat.conf` and reloads NAT service. | Port responds on `127.0.0.1:<host_port>`. |
| 49 | Remove Port Forwarding | Yes | A / B / C | `DELETE /vmnet/{net}/portforward/{proto}/{port}` | VMnet, Protocol, Host Port | Admin (for config edit) / User (REST) | Any | Removes rule from NAT table. | Port closed on host. |
| 50 | Set Static DHCP Reservation | Yes | A / C | `PUT /vmnet/{net}/mactoip/{mac}` or edit `vmnetdhcp.conf` | VMnet, Guest MAC, Fixed IP Address | Admin / REST Auth | Powered Off (before lease) | Guest will consistently receive designated IP. | Lease entry confirmed in `vmnetdhcp.conf`. |
| 51 | Restart Host Virtual Network | Yes | B / E | `vnetlib64.exe --stop nat` followed by `--start nat` | Component name | Administrator | Any | Temporarily drops active NAT/DHCP connections. | Services `VMware NAT Service` Running. |
| **VIII. GUEST OS OPERATIONS (VMWARE TOOLS)** | | | | | | | | | |
| 52 | Check Tools State | Yes | B / A | `vmrun.exe -T ws checkToolsState "<vmx>"` or `vmcli Tools Query` | Path to `.vmx` | Standard User | Running | Returns `installed`, `running`, or `unmanaged`. | Output string matching. |
| 53 | Run Executable in Guest | Yes | B / D | `vmrun.exe -T ws -gu <user> -gp <pass> runProgramInGuest "<vmx>" <prog> [args]` | Path to `.vmx`, Guest User, Guest Pass, Program, Args | Guest Credentials | Running | Blocking unless `-noWait` is specified. | Exit code of guest program. |
| 54 | Run Shell Script in Guest | Yes | B / D | `vmrun.exe -T ws -gu <user> -gp <pass> runScriptInGuest "<vmx>" <interp> <script>` | Path to `.vmx`, Interpreter (`/bin/bash` or `cmd.exe`), Script Text | Guest Credentials | Running | Script length subject to command line buffer limits. | Captured output / exit code. |
| 55 | Copy File Host -> Guest | Yes | B / D | `vmrun.exe -T ws -gu <user> -gp <pass> CopyFileFromHostToGuest "<vmx>" <host> <guest>` | Host Path, Guest Path | Guest Credentials | Running | Limited by guest filesystem permissions. | `fileExistsInGuest` verification. |
| 56 | Copy File Guest -> Host | Yes | B / D | `vmrun.exe -T ws -gu <user> -gp <pass> CopyFileFromGuestToHost "<vmx>" <guest> <host>` | Guest Path, Host Path | Guest Credentials | Running | File written to local host filesystem. | Local `Test-Path` on host. |
| 57 | Test File Exists in Guest | Yes | B / D | `vmrun.exe -T ws -gu <user> -gp <pass> fileExistsInGuest "<vmx>" <guest_path>` | Path to `.vmx`, Guest Path | Guest Credentials | Running | Fast Boolean check. | Exit code 0 (exists) vs 1. |
| 58 | List Processes in Guest | Yes | B / D | `vmrun.exe -T ws -gu <user> -gp <pass> listProcessesInGuest "<vmx>"` | Path to `.vmx` | Guest Credentials | Running | Returns tabular PID and command names. | Regex parsing of process table. |
| 59 | Kill Process in Guest | Yes | B / D | `vmrun.exe -T ws -gu <user> -gp <pass> killProcessInGuest "<vmx>" <pid>` | Path to `.vmx`, Process ID | Guest Credentials | Running | Requires sufficient privileges inside guest OS. | Verify PID absent from `listProcesses`. |
| 60 | Manage Shared Folders (HGFS) | Yes | B / D | `vmrun.exe -T ws addSharedFolder "<vmx>" <share_name> <host_path>` | Share Name, Host Path | Guest Credentials | Running | Requires kernel `open-vm-tools` HGFS module loaded. | Mount directory present in guest `/mnt/hgfs`. |
| **IX. SCREEN CAPTURE & GUI INTERACTION** | | | | | | | | | |
| 61 | Capture Screen via MKS | Yes | B | `vmcli.exe "<vmx>" MKS captureScreenshot "<out.png>"` | Path to `.vmx`, Output PNG Path | Standard User | Running | Works headlessly without guest login or guest tools! | Host file exists, PNG header valid (`0x89504E47`), size > 1KB. |
| 62 | Capture Screen via Tools | Yes | B / D | `vmrun.exe -T ws -gu <u -gp <p> captureScreen "<vmx>" "<out.png>"` | Path to `.vmx`, Output PNG Path | Guest Credentials | Running | Fails if user is not logged in to active interactive session. | Image file verified. |
| 63 | Native VNC Framebuffer Access | Yes | C / F | Enable VNC in `.vmx` (`RemoteDisplay.vnc.enabled = "TRUE"`) | Port (5900+N), Password | Standard User | Running | Provides raw RFB protocol stream directly from hypervisor. | Connect TCP socket to 127.0.0.1:5900. |
| 64 | Send Keystrokes via MKS | Yes | B | `vmcli.exe "<vmx>" MKS sendKeySequence "<sequence>"` | Path to `.vmx`, Keystroke sequence | Standard User | Running | Injects HID scancodes directly into virtual keyboard hardware. | Follow up with screenshot to observe screen change. |
| 65 | Send Keystrokes via Tools | Yes | B / D | `vmrun.exe -T ws -gu <u -gp <p> typeKeystrokesInGuest "<vmx>" "<text>"` | Path to `.vmx`, Text | Guest Credentials | Running | Injects at OS window level; sensitive to active window focus. | Verification via guest command check. |
| 66 | Win32 GUI Control | Yes | F | Win32 API (`FindWindowEx`, `PrintWindow`) on `vmware.exe` | Window Handle / Process ID | Standard User | Running | Requires visible interactive Windows desktop session. | Window grab returns bitmap. |
| **X. DIAGNOSTICS & FORENSICS** | | | | | | | | | |
| 67 | Convert Checkpoint to Core Dump | Yes | B | `vmss2core.exe -N <vmss_file> <vmem_file>` | Path to `.vmss` / `.vmsn`, memory file | Standard User | Suspended / Checkpoint | Generates Linux GDB core or Windows WinDbg dump from checkpoint. | Core file created and parsed by GDB/WinDbg. |
| 68 | Inspect VM Lock Files (`.lck`) | Yes | C / E | Filesystem scan in VM directory for `*.lck` | Path to VM directory | Standard User | Any | Identifies stale lock files preventing VM boot after crashes. | Check lock directory contents and PID. |
| 69 | Parse `vmware.log` | Yes | C / E | Text stream parser on `vmware.log` | Path to VM directory | Standard User | Any | Contains authoritative hypervisor boot, panic, and device error codes. | Extract `ERROR`, `PANIC`, `VIX` log lines. |
| 70 | Query Hyper-V / WHP Status | Yes | E | PowerShell `Get-Process vmcompute, vmms` / `Get-CimInstance` | None | Standard User | Any | Confirms whether VMware is operating in native VMX mode or WHP mode. | Output WHP boolean flag. |
| **XI. AUTOMATED PROVISIONING (MEDIA INJECTION)** | | | | | | | | | |
| 71 | Author Cloud-Init / Answer ISO | Yes | B | `mkisofs.exe -o <iso_path> -J -R -V cidata <staging_dir>` | Output ISO path, Volume label, Source files | Standard User | N/A | Uses bundled `mkisofs.exe` without third-party dependencies. | ISO file created with valid ISO9660 header. |
| 72 | Attach Answer ISO to VM | Yes | B / C | `dictTool.exe set "<vmx>" sata0:1.fileName="<iso>"` | Path to `.vmx`, ISO path | Standard User | Powered Off | Configures virtual CDROM to boot unattended install payload. | Re-query VMX configuration. |

---

## 3. High-Risk / Partially Supported Operations (Class G)

1. **Hot CPU / RAM Removal**:
   - *Status*: Unsupported on Workstation hosted architecture. VMware Workstation supports CPU and RAM Hot-Add, but Hot-Remove requires enterprise ESXi hypervisors.
2. **Key-less vTPM on Workstation 25H2**:
   - *Status*: Requires VM encryption passwords (`-vp`) or specific Workstation configuration flags. Modifying TPM keys without matching NVRAM state renders Windows 11 BitLocker unbootable.
3. **Automated GUI Menu Automation**:
   - *Status*: Fragile. `vmware.exe` does not provide an automation COM server; UI automation via Win32 accessibility hooks is prone to timing issues and window occlusion. Headless CLI (`vmcli`, `vmrun`, `dictTool`) and VNC must always be preferred.
