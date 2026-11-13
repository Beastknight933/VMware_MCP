# Universal VMware Workstation MCP - Configuration Guide

This guide details all configuration options, environment variables, operating modes, and security policies for the **Universal VMware Workstation MCP Server**.

---

## 1. Centralized Configuration Architecture

The server utilizes a centralized, immutable configuration model managed by `vmware_mcp.config.VMwareMCPConfig`. Settings can be specified via:
1. **Environment Variables** (prefixed with `VMWARE_MCP_`)
2. **Configuration Object** (`vmware_mcp.config.VMwareMCPConfig` in Python code)
3. **MCP Client Manifests** (`antigravity.json`, `claude.json`, `codex.json`)

---

## 2. Environment Variables Reference

| Variable | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `VMWARE_MCP_READ_ONLY_MODE` | Boolean | `false` | When `true`, enforces strict read-only operation. Blocks all VM creation, power mutations, hardware changes, snapshot modifications, and deletions. Dry-run previews remain allowed. |
| `VMWARE_MCP_REQUIRE_CONFIRMATION` | Boolean | `true` | When `true`, destructive actions (e.g. `vm_delete`, snapshot deletion) require explicit confirmation tokens (`confirm_destruction=True` / `confirmation_token="CONFIRM_DELETE"`). |
| `VMWARE_MCP_ENFORCE_PATH_CONTAINMENT` | Boolean | `false` | When `true`, restricts all file operations, VMX paths, VMDKs, ISOs, and backups strictly within `allowed_roots`. |
| `VMWARE_MCP_ALLOWED_ROOTS` | String | `""` | Semicolon-delimited list of directories allowed for VM operations when path containment is enforced (e.g., `C:\Virtual Machines;D:\VMs`). |
| `VMWARE_MCP_ENABLE_HOST_EXECUTION` | Boolean | `false` | When `false`, blocks execution of any host binary not in the hypervisor whitelist (`vmrun`, `vmcli`, `dictTool`, `vmware-vdiskmanager`, `powershell`, etc.). |
| `VMWARE_MCP_LOG_LEVEL` | String | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`). |
| `VMWARE_MCP_LOG_FILE` | String | `~/.vmware_mcp/logs/server.log` | Destination path for structured server log files. |
| `VMWARE_MCP_LOG_FORMAT` | String | `text` | Log format: `text` (human-readable) or `json` (NDJSON structured logging). |
| `VMWARE_MCP_AUDIT_LOG_FILE` | String | `~/.vmware_mcp/audit/audit.jsonl` | File destination for tamper-evident JSONL operation audit trails. All credentials and secrets are automatically redacted. |
| `VMWARE_MCP_DEFAULT_TIMEOUT` | Float | `60.0` | Default timeout in seconds for hypervisor CLI executions before triggering automatic process-tree cancellation. |
| `VMWARE_MCP_HOST` | String | `127.0.0.1` | Local IP address for Streamable HTTP / SSE transport binding. |
| `VMWARE_MCP_PORT` | Integer | `8000` | Port for Streamable HTTP / SSE transport binding. |
| `VMWARE_MCP_DISCOVERY_FALLBACK` | Boolean | `true` | When `true`, scans standard Windows paths if registry detection is blocked or incomplete. |

---

## 3. Operational Modes

### A. Production Guarded Mode (Recommended Default)
```env
VMWARE_MCP_READ_ONLY_MODE=false
VMWARE_MCP_REQUIRE_CONFIRMATION=true
VMWARE_MCP_ENABLE_HOST_EXECUTION=false
VMWARE_MCP_ENFORCE_PATH_CONTAINMENT=true
VMWARE_MCP_ALLOWED_ROOTS=C:\Virtual Machines;D:\VMs
```
- Full VM lifecycle, hardware configuration, in-guest execution, and snapshots are active.
- Accidental VM deletion is strictly prevented without explicit tokens.
- Path traversal outside designated VM folders is blocked.
- Host binary execution is restricted exclusively to VMware hypervisor binaries.

### B. Audit / Read-Only Mode
```env
VMWARE_MCP_READ_ONLY_MODE=true
```
- Ideal for security auditing, compliance reviews, and infrastructure planning.
- All mutating tools (`vm_power_on`, `vm_create`, `hw_set_*`, `guest_exec`, `guest_write_file`) raise `VMwareReadOnlyError`.
- Agents can still inspect configurations, read logs, run diagnostics, and plan configuration changes via dry-run previews (`dry_run=True`).

### C. Unrestricted Automation Mode
```env
VMWARE_MCP_READ_ONLY_MODE=false
VMWARE_MCP_REQUIRE_CONFIRMATION=false
VMWARE_MCP_ENABLE_HOST_EXECUTION=true
```
- Designed for fully automated headless test harnesses, CI/CD runners, and autonomous multi-VM deployment pipelines.

---

## 4. In-Guest Credential Profiles

In-guest credentials can be securely saved in the encrypted local vault rather than repeatedly passing credentials in chat or tool parameters:

```json
// Example call to guest_set_credential
{
  "profile_name": "ubuntu_default",
  "username": "developer",
  "password": "SuperSecretPassword123!",
  "os_type": "linux",
  "notes": "Standard Ubuntu non-root dev credentials"
}
```

Stored credentials:
- Are encrypted at rest using AES-GCM machine-bound keys.
- Are never echoed in tool responses or logged in plain text.
- Can be referenced in `guest_exec`, `guest_copy_to`, and `guest_list_processes` simply by passing `profile_name="ubuntu_default"`.
