# Universal VMware Workstation MCP - Security Architecture & Hardening Guide

This document details the multi-layered security architecture, guardrails, threat model, and defense-in-depth protections implemented in the **Universal VMware Workstation MCP Server**.

---

## 1. Threat Model & Trust Boundaries

The server operates at the intersection of four distinct trust domains:

```
┌────────────────────────────────────────────────────────┐
│                   AI MCP Client / Agent                │
│         (External LLM, Antigravity, Claude, Codex)     │
└───────────────────────────┬────────────────────────────┘
                            │ MCP Protocol (JSON-RPC)
┌───────────────────────────▼────────────────────────────┐
│         VMware MCP Server & Security Guardrails        │
│  [PermissionController] [PathGuard] [HostGuard]        │
│  [SecretRedactor]       [CredentialVault]              │
└───────────────────────────┬────────────────────────────┘
              ┌─────────────┴─────────────┐
              │ Subprocess (shell=False)  │
┌─────────────▼─────────────┐ ┌───────────▼──────────────┐
│  Host OS & Hypervisor CLI │ │     Guest Operating      │
│  (vmrun, vmcli, dictTool) │ │      Systems (VMs)       │
└───────────────────────────┘ └──────────────────────────┘
```

### Potential Threat Vectors Addressed
1. **Unintended Destruction**: An agent hallucinating or issuing batch cleanup commands that delete active VMs or host files.
2. **Directory Traversal**: Manipulated paths escaping VM directories (`..\..\Windows\System32`).
3. **DOS Device Hanging**: Exploitation of legacy Windows reserved names (`CON`, `NUL`, `AUX`, `COM1`) causing OS thread hangs.
4. **Command Injection**: Arbitrary shell injection via unsanitized command parameters.
5. **Arbitrary Host Binary Execution**: An agent attempting to execute arbitrary executables on the host (`curl`, `calc`, `bash`).
6. **Credential Leakage**: Passwords, API tokens, or SSH private keys leaking into LLM conversation logs or audit files.
7. **Cross-Tenant or Shared Host Interference**: Simultaneous operations colliding on the same `.vmx` or `.lck` directories.

---

## 2. Implemented Defense-in-Depth Guardrails

### A. Permission Controller & Operating Modes
Every tool and internal engine operation is categorized under `OperationType`:
- `READ`: Safe query and status operations (e.g. `vm_list`, `vm_get_state`, `diagnose_vm_logs`).
- `MUTATE`: State changes that alter configurations or power state (e.g. `vm_power_on`, `hw_set_cpu`, `guest_exec`).
- `DESTRUCTIVE`: Irreversible deletions (e.g. `vm_delete`, `vm_snapshot_delete`).

#### Enforcements:
- **Read-Only Mode (`VMWARE_MCP_READ_ONLY_MODE=true`)**: Instantly rejects all `MUTATE` and `DESTRUCTIVE` operations with `VMwareReadOnlyError`. Dry-run planning previews (`dry_run=True`) remain fully functional.
- **Confirmation Tokens (`VMWARE_MCP_REQUIRE_CONFIRMATION=true`)**: Destructive operations cannot execute without explicit confirmation parameters (`confirm_destruction=True` and `target_name_match="<VM name>"`).

### B. PathGuard & Boundary Confinement
Implemented in `vmware_mcp.security.path_guard.PathGuard`:
- **Null-Byte Injection Defense**: Immediately rejects any string containing `\x00` with `ERR_NULL_BYTE_DETECTED`.
- **Windows Reserved DOS Device Defense**: Blocks paths containing `CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9` (including extensions like `aux.vmx` or `nul.txt`) preventing Windows kernel IO hangs.
- **Canonical Boundary Containment**: Enforces that resolved paths must reside inside designated `allowed_roots` or VM parent directories.
- **Protected Critical Roots Defense**: `vm_delete` explicitly rejects attempts to delete system roots (`C:\`, `C:\Windows`, `C:\Program Files`, `C:\Users\<user>`, `Documents`, `Desktop`).

### C. HostGuard & Host Execution Defense
Implemented in `vmware_mcp.security.host_guard.HostGuard`:
- **Strict Binary Whitelist**: Subprocesses can only spawn sanctioned VMware hypervisor binaries (`vmrun.exe`, `vmcli.exe`, `dictTool.exe`, `vmware-vdiskmanager.exe`, `vmware.exe`) and diagnostic tools (`powershell.exe`, `ping.exe`, `net.exe`, `sc.exe`).
- **Zero Arbitrary Execution**: Calling unwhitelisted binaries (`calc.exe`, `curl.exe`, `bash.exe`) raises `VMwareSecurityError: ERR_UNAUTHORIZED_HOST_EXECUTION`.

### D. Safe Subprocess Execution (Command Injection Defense)
Implemented in `vmware_mcp.process.ProcessRunner`:
- **Strict Argument Vectors**: All hypervisor commands are executed as discrete argument lists (`List[str]`).
- **No Shell Interpolation**: Subprocesses are spawned strictly with `shell=False` via `asyncio.create_subprocess_exec`. No command line strings are passed to `cmd.exe /c` or bash strings.
- **Deterministic Timeouts**: Operations carry strict deadlines (default: 60s) and automatically terminate orphaned child process trees if exceeded.

### E. Secret Redactor & Zero Credential Exposure
Implemented in `vmware_mcp.security.redactor.SecretRedactor`:
- **Recursive Payload Scrubbing**: All audit events, log messages, and error payloads pass through `SecretRedactor.redact`.
- **Pattern Matching**: Automatically detects and masks:
  - Common sensitive keys (`password`, `guest_password`, `secret`, `token`, `api_key`, `auth_token`).
  - Private keys (`BEGIN RSA PRIVATE KEY`, `BEGIN OPENSSH PRIVATE KEY`).
  - HTTP Authorization headers (`Bearer ...`, `Basic ...`).
  - VMX plain text passwords (`remotedisplay.vnc.password = "******"`).

### F. Encrypted In-Guest Credential Vault
Implemented in `vmware_mcp.guest.credentials.CredentialVault`:
- Guest operating system credentials can be stored once under profile names (e.g. `dev_ubuntu`).
- Passwords are encrypted at rest using machine-bound AES-GCM encryption keys.
- AI agents reference profiles by name, preventing guest credentials from appearing in LLM prompt contexts.
