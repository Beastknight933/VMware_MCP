"""
Structured Exception Hierarchy and Error Taxonomy for VMware MCP.
"""

from typing import Any, Dict, Optional


class VMwareMCPError(Exception):
    """Base exception for all VMware MCP server errors with structured diagnostic payload."""

    def __init__(
        self,
        message: str,
        code: str = "ERR_GENERIC_VMWARE_ERROR",
        category: str = "GENERAL",
        details: Optional[Dict[str, Any]] = None,
        remediation: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.category = category
        self.details = details or {}
        self.remediation = remediation or "Inspect host environment and logs for additional context."

    def to_dict(self) -> Dict[str, Any]:
        """Convert exception into a standardized dictionary for MCP tool error responses."""
        return {
            "success": False,
            "error": {
                "code": self.code,
                "category": self.category,
                "message": self.message,
                "details": self.details,
                "remediation": self.remediation,
            },
        }


class VMwareDiscoveryError(VMwareMCPError):
    """Raised when VMware Workstation installation cannot be detected or verified."""

    def __init__(
        self,
        message: str,
        code: str = "ERR_VMWARE_NOT_FOUND",
        details: Optional[Dict[str, Any]] = None,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=message,
            code=code,
            category="DISCOVERY",
            details=details,
            remediation=remediation or "Ensure VMware Workstation Pro is installed and registry keys exist.",
        )


class VMwareBinaryNotFoundError(VMwareDiscoveryError):
    """Raised when an essential VMware binary (e.g. vmrun, vmcli, dictTool) is missing."""

    def __init__(
        self,
        binary_name: str,
        searched_paths: Optional[list] = None,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"Required VMware executable '{binary_name}' was not found.",
            code="ERR_BINARY_NOT_FOUND",
            details={"binary_name": binary_name, "searched_paths": searched_paths or []},
            remediation=remediation or f"Verify that VMware Workstation includes {binary_name} and install path is intact.",
        )


class VMwareExecutionError(VMwareMCPError):
    """Raised when a hypervisor CLI command fails or returns a non-zero exit code."""

    def __init__(
        self,
        command: str,
        exit_code: int,
        stdout: str,
        stderr: str,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"Hypervisor command failed with exit code {exit_code}: {stderr.strip() or stdout.strip()}",
            code="ERR_COMMAND_FAILED",
            category="EXECUTION",
            details={
                "command": command,
                "exit_code": exit_code,
                "stdout": stdout,
                "stderr": stderr,
            },
            remediation=remediation or "Review hypervisor command output and verify VM state.",
        )


class VMwareTimeoutError(VMwareMCPError):
    """Raised when an operation exceeds its configured execution timeout."""

    def __init__(
        self,
        command: str,
        timeout_sec: float,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"Hypervisor operation timed out after {timeout_sec:.1f} seconds: {command}",
            code="ERR_OPERATION_TIMEOUT",
            category="TIMEOUT",
            details={"command": command, "timeout_sec": timeout_sec},
            remediation=remediation or "Check if VM is hung, awaiting interactive GUI input, or under heavy host load.",
        )


class VMwareSecurityError(VMwareMCPError):
    """Raised when a security guardrail (e.g. path traversal, unverified destruction) is violated."""

    def __init__(
        self,
        message: str,
        code: str = "ERR_SECURITY_VIOLATION",
        details: Optional[Dict[str, Any]] = None,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=message,
            code=code,
            category="SECURITY",
            details=details,
            remediation=remediation or "Ensure target paths reside within allowed virtual machine directories.",
        )


class VMwareReadOnlyError(VMwareSecurityError):
    """Raised when a mutating or destructive operation is attempted in read-only mode."""

    def __init__(
        self,
        operation: str,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"Operation '{operation}' rejected: VMware MCP server is operating in READ-ONLY mode.",
            code="ERR_READ_ONLY_MODE",
            details={"operation": operation, "mode": "read_only"},
            remediation=remediation or "Disable read-only mode by unsetting VMWARE_MCP_READ_ONLY_MODE or setting config.read_only_mode = False.",
        )


class VMwarePathTraversalError(VMwareSecurityError):
    """Raised when an operation attempts to access files outside authorized boundary roots."""

    def __init__(
        self,
        attempted_path: str,
        allowed_roots: Optional[list] = None,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"Path traversal detected: Path '{attempted_path}' is outside designated allowed boundary roots.",
            code="ERR_PATH_TRAVERSAL",
            details={"attempted_path": attempted_path, "allowed_roots": allowed_roots or []},
            remediation=remediation or "Ensure target paths reside strictly within authorized virtual machine directories.",
        )


class VMwareConfirmationRequiredError(VMwareSecurityError):
    """Raised when a destructive operation is invoked without required confirmation token."""

    def __init__(
        self,
        operation: str,
        expected_token: str,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"Destructive operation '{operation}' rejected: Explicit confirmation token required.",
            code="ERR_CONFIRMATION_REQUIRED",
            details={"operation": operation, "required_token": expected_token},
            remediation=remediation or f"Provide explicit confirmation parameter (e.g. confirmation_token='{expected_token}').",
        )


class VMwareServiceError(VMwareMCPError):
    """Raised when an essential Windows service for VMware is stopped or unresponsive."""

    def __init__(
        self,
        service_name: str,
        current_state: str,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"Required VMware Windows service '{service_name}' is not running (Current: {current_state}).",
            code="ERR_SERVICE_NOT_RUNNING",
            category="SERVICE",
            details={"service_name": service_name, "current_state": current_state},
            remediation=remediation or f"Start the '{service_name}' service via Windows Services or net start {service_name}.",
        )


class VMwareUnsupportedCapabilityError(VMwareMCPError):
    """Raised when an operation is requested that cannot be fulfilled in the current deployment mode or without required host bridge."""

    def __init__(
        self,
        capability: str,
        deployment_mode: str = "docker",
        details: Optional[Dict[str, Any]] = None,
        remediation: Optional[str] = None,
        message: Optional[str] = None,
    ):
        det = details or {}
        det.update({"capability": capability, "deployment_mode": deployment_mode})
        super().__init__(
            message=message or f"Capability '{capability}' is unsupported in {deployment_mode} mode without an active Windows Host Bridge.",
            code="ERR_UNSUPPORTED_CAPABILITY",
            category="CAPABILITY",
            details=det,
            remediation=remediation or (
                "Ensure required graphical environment and automation tools are available on the host."
            ),
        )


class VMwareBridgeError(VMwareMCPError):
    """Raised when communication with or execution on the Windows Host Bridge fails."""

    def __init__(
        self,
        message: str,
        code: str = "ERR_HOST_BRIDGE_ERROR",
        details: Optional[Dict[str, Any]] = None,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=message,
            code=code,
            category="BRIDGE",
            details=details,
            remediation=remediation or "Ensure the Windows Host Bridge daemon is running and reachable.",
        )


class VMwareBridgeAuthenticationError(VMwareBridgeError):
    """Raised when Host Bridge pairing or HMAC request signature authentication fails."""

    def __init__(
        self,
        message: str = "Host Bridge authentication failed: Invalid token or expired HMAC signature.",
        details: Optional[Dict[str, Any]] = None,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=message,
            code="ERR_UNAUTHORIZED",
            details=details,
            remediation=remediation or "Verify that VMWARE_MCP_BRIDGE_TOKEN matches the token issued by the Host Bridge.",
        )


class VMwareSessionZeroError(VMwareBridgeError):
    """Raised when GUI operations are attempted within a Windows Session 0 service context."""

    def __init__(
        self,
        operation: str,
        session_id: int = 0,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"GUI operation '{operation}' rejected: Windows Session 0 isolation prevents desktop GUI interaction.",
            code="ERR_SESSION_ZERO_ISOLATION",
            details={"operation": operation, "session_id": session_id},
            remediation=remediation or (
                "The Windows Host Bridge must run as an interactive user-session process (Session 1+). "
                "Do not run the Host Bridge as a Windows background Service."
            ),
        )


class VMwareDesktopLockedError(VMwareBridgeError):
    """Raised when GUI input or screen capture is attempted while the Windows interactive desktop is locked."""

    def __init__(
        self,
        operation: str,
        details: Optional[Dict[str, Any]] = None,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"Operation '{operation}' rejected: The host interactive Windows desktop is locked or switched to Winlogon.",
            code="ERR_DESKTOP_LOCKED",
            details=details,
            remediation=remediation or (
                "Unlock the Windows user desktop to enable Win32 input injection and GDI surface capture, "
                "or utilize headless MKS framebuffer capture."
            ),
        )


class VMwareArchitectureIncompatibleError(VMwareMCPError):
    """Raised when a VM's guest architecture is incompatible with the host CPU architecture."""

    def __init__(
        self,
        vmx_path: str,
        vm_arch: str,
        host_arch: str,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=(
                f"Architecture mismatch: Virtual machine '{vmx_path}' is configured for {vm_arch} guest architecture, "
                f"which cannot execute natively on {host_arch} host."
            ),
            code="ERR_ARCHITECTURE_INCOMPATIBLE",
            category="ARCHITECTURE",
            details={"vmx_path": vmx_path, "vm_arch": vm_arch, "host_arch": host_arch},
            remediation=remediation or (
                f"Ensure the guest OS architecture ({vm_arch}) matches host virtualization capabilities ({host_arch}). "
                "Apple Silicon (ARM64) Macs running VMware Fusion only support ARM64 guests."
            ),
        )


class VMwareMacOSPermissionError(VMwareMCPError):
    """Raised when macOS Accessibility or Screen Recording permissions are denied or missing."""

    def __init__(
        self,
        permission_type: str,
        operation: str,
        remediation: Optional[str] = None,
    ):
        super().__init__(
            message=f"macOS {permission_type} permission is required for '{operation}' but was denied or not granted.",
            code="ERR_MACOS_PERMISSION_DENIED",
            category="PERMISSIONS",
            details={"permission_type": permission_type, "operation": operation},
            remediation=remediation or (
                f"Open System Settings > Privacy & Security > {permission_type}, and grant access "
                "to the running terminal or Python application."
            ),
        )

