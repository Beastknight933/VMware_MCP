# SECURITY MODEL & GOVERNANCE: UNIVERSAL VMWARE WORKSTATION MCP

This document establishes the security architecture, privilege boundaries, credential protection protocols, path confinement sandboxing, and audit logging standards for the **Universal VMware Workstation MCP Server**.

---

## 1. Threat Modeling & Risk Surface

Virtualization automation through an AI model context protocol introduces unique threat vectors:

1. **Host Path Traversal**: An LLM could attempt to access arbitrary host directories or system files via VM paths, disk image paths, or file-copy endpoints.
2. **Host Command Injection**: Untrusted input interpolated into shell commands or script execution arguments could execute arbitrary code on the Windows host.
3. **Accidental VM Destruction**: A misaligned or confused agent could delete critical virtual machines, purge virtual disks, or revert snapshots containing uncommitted code.
4. **Credential Leakage**: Guest OS root/admin passwords, REST API basic authentication tokens, or VM encryption keys (`-vp`) leaking into MCP context transcripts or debug logs.
5. **Denial of Service**: Spawning uncontrolled virtual machines or expanding virtual disks until host physical drive space and RAM are exhausted.

---

## 2. Privilege Separation Architecture

The platform strictly segregates capabilities between **Standard User** and **Elevated Administrator** contexts:

```mermaid
flowchart TD
    subgraph Non_Elevated ["Standard User Context (Default / Least Privilege)"]
        VM_User["VM Lifecycle (Start, Stop, Reset, Suspend)<br/>VM Creation & Cloning<br/>Hardware Configuration via dictTool<br/>Snapshot Management<br/>MKS Framebuffer Capture & Key Injection<br/>Guest Command Execution (with Guest Auth)<br/>Passive DHCP Lease Reading"]
    end

    subgraph Elevated ["Elevated Administrator Context (UAC Required)"]
        VM_Admin["Modifying Host Virtual Switch Bindings (vnetlib64)<br/>Modifying Global vmnetnat.conf & vmnetdhcp.conf<br/>Binding Host Privileged Ports (< 1024)<br/>Restarting Core Windows Virtualization Services<br/>Direct Physical Drive / Raw Disk Mapping"]
    end
```

### 2.1 Principle of Least Privilege
- The MCP Server is designed to execute entirely within a **Standard User** process session.
- 95% of all virtualization capabilities (`vmrun`, `vmcli`, `dictTool`, `vmware-vdiskmanager`, MKS capture, snapshot management, guest operations, and passive lease reading) require only Standard User privileges.
- Operations requiring Administrator privileges (such as reconfiguring physical adapter bridging or modifying global `vmnetnat.conf` directly) are isolated into explicit guarded tools that check for process elevation before attempting execution, returning a structured `INSUFFICIENT_HOST_PRIVILEGES` error if un-elevated.

---

## 3. Host Isolation & Sandboxing Boundaries

### 3.1 Path Traversal Prevention
All file paths supplied by the client (`vmx_path`, `vmdk_path`, `iso_path`, `host_path`) are sanitized against strict directory boundaries:
- **Canonicalization**: Paths are resolved using absolute canonical paths (`GetFullPathName` / `Path.resolve()`), resolving all `..` sequences, symbolic links, and junction points.
- **Root Whitelisting**: The server enforces a configurable `allowed_vm_roots` directory list (e.g., `C:\Users\<user>\Documents\Virtual Machines`, `D:\VMs`). Any operation targeting paths outside the allowed roots is rejected immediately with a `PATH_ACCESS_DENIED` violation.
- **System Directory Guard**: Direct operations targeting Windows system directories (`C:\Windows`, `C:\Program Files`, `C:\ProgramData` outside VMware's designated subfolder) are forbidden unconditionally.

### 3.2 Host Command Injection Defenses
- **Zero Raw Shell String Interpolation**: The Command Execution Engine never passes raw concatenated strings to `cmd.exe` or `powershell.exe -Command`.
- **Argument Vector Invocation**: All hypervisor binaries are spawned using discrete argument arrays (`string[] args` via Win32 `CreateProcess` or `.NET ProcessStartInfo.ArgumentList`), ensuring that spaces, quotes, and shell metacharacters (`&`, `|`, `;`, `$`, `` ` ``) cannot escape into shell commands.

---

## 4. Credential Management & Memory Hygiene

### 4.1 Transient In-Memory Handling
- Guest OS credentials (`guest_username`, `guest_password`) and VM encryption keys (`-vp`) are consumed only during the execution of the requested tool.
- Sensitive strings are stored in protected memory buffers and cleared after process execution.
- Credentials are **never** persisted to server configuration files, scratch disks, or environment variables.

### 4.2 Scrubbing Transcripts & Logs
- The server contains an automated redaction filter on all loggers:
  - CLI argument lists are scrubbed: `-gp <password>` and `-vp <password>` are sanitized to `[REDACTED]`.
  - HTTP `Authorization: Basic <hash>` headers are masked in all diagnostic dumps.

---

## 5. Destructive Operations Guardrails

To protect against agent hallucinations and accidental data loss, destructive operations require explicit safety tokens:

| Operation | Risk Level | Guardrail Mechanism | Required Parameter |
| :--- | :--- | :--- | :--- |
| `vm_delete` | **CRITICAL** (Permanent File Loss) | Two-step confirmation or explicit override flag. | `confirm_destruction: true` + `target_name_match: "<name>"` |
| `vm_power_off` (`mode: "hard"`) | **HIGH** (Filesystem Corruption) | Defaults to `soft` shutdown; `hard` requires explicit timeout or flag. | `mode: "hard"` |
| `snapshot_revert` | **HIGH** (Uncommitted Data Loss) | Rejects if current VM state has uncommitted changes unless forced. | `force_discard_current_state: true` |
| `snapshot_delete` (`andDeleteChildren`) | **HIGH** (Branch Pruning) | Warns when deleting snapshot subtrees. | `recursive: true` |
| `diag_clean_stale_locks` | **MEDIUM** (Crash Recovery) | Actively verifies owning PID is dead before allowing lock purging. | `force: true` |

---

## 6. Structured Audit Logging

Every interaction with the MCP server is written to a local append-only JSON Lines (`audit.jsonl`) file, ensuring complete visibility into agent activities:

### 6.1 Audit Event Schema
```json
{
  "timestamp": "2026-11-13T21:05:42.128Z",
  "event_id": "aud_01jb948x7a6c",
  "client_id": "antigravity-coordinator-agent",
  "tool_name": "vm_power_on",
  "target_vmx": "C:\\Virtual Machines\\Ubuntu 64-bit\\Ubuntu 64-bit.vmx",
  "parameters": {
    "headless": true
  },
  "execution": {
    "engine_used": "exec-engine/vmcli",
    "exit_code": 0,
    "duration_ms": 1150
  },
  "result": {
    "status": "SUCCESS",
    "verified": true,
    "new_state": "on"
  },
  "security_context": {
    "host_elevated": false,
    "user": "gaumi"
  }
}
```

### 6.2 Audit Log Integrity
- Logs are rotated automatically upon reaching 50MB.
- The log directory (`%LOCALAPPDATA%\VMware_MCP\logs\audit.jsonl`) is locked to the local user context with restrictive ACLs (`Administrators:F`, `SYSTEM:F`, `CurrentOwner:R/W`).
