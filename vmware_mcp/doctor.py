"""
Cross-Platform Pre-Flight Health and Diagnostics Engine (vmware-mcp doctor).

Inspects host environment, hypervisor installation, required binaries,
system services, GUI automation prerequisites, TCC privacy permissions,
and MCP runtime dependencies across Windows, Linux, and macOS.
"""

from dataclasses import dataclass, field
import importlib.util
import os
from pathlib import Path
import platform
import shutil
import sys
from typing import Any, Dict, List, Optional

from vmware_mcp.host import get_host_adapter
from vmware_mcp.hypervisor import get_hypervisor_adapter


@dataclass
class CheckItem:
    """Individual diagnostic check result."""
    name: str
    category: str
    status: str  # "PASS", "WARN", "FAIL"
    message: str
    remediation: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DoctorReport:
    """Aggregate health and diagnostic report."""
    os_name: str
    os_version: str
    cpu_architecture: str
    is_apple_silicon: bool
    hypervisor_name: Optional[str]
    hypervisor_version: Optional[str]
    checks: List[CheckItem] = field(default_factory=list)

    @property
    def passed_count(self) -> int:
        return sum(1 for c in self.checks if c.status == "PASS")

    @property
    def warn_count(self) -> int:
        return sum(1 for c in self.checks if c.status == "WARN")

    @property
    def fail_count(self) -> int:
        return sum(1 for c in self.checks if c.status == "FAIL")

    @property
    def is_healthy(self) -> bool:
        return self.fail_count == 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert report to structured dictionary."""
        return {
            "summary": {
                "healthy": self.is_healthy,
                "passed": self.passed_count,
                "warnings": self.warn_count,
                "failures": self.fail_count,
            },
            "environment": {
                "os_name": self.os_name,
                "os_version": self.os_version,
                "cpu_architecture": self.cpu_architecture,
                "is_apple_silicon": self.is_apple_silicon,
                "hypervisor_name": self.hypervisor_name,
                "hypervisor_version": self.hypervisor_version,
            },
            "checks": [
                {
                    "name": c.name,
                    "category": c.category,
                    "status": c.status,
                    "message": c.message,
                    "remediation": c.remediation,
                    "details": c.details,
                }
                for c in self.checks
            ],
        }

    def render_text(self, use_color: bool = True) -> str:
        """Render report as formatted human-readable terminal output."""
        GREEN = "\033[92m" if use_color else ""
        YELLOW = "\033[93m" if use_color else ""
        RED = "\033[91m" if use_color else ""
        CYAN = "\033[96m" if use_color else ""
        BOLD = "\033[1m" if use_color else ""
        RESET = "\033[0m" if use_color else ""

        lines = []
        lines.append(f"{BOLD}{CYAN}=== Universal VMware Desktop Hypervisor MCP Doctor ==={RESET}")
        lines.append(f"Host OS: {self.os_name.capitalize()} ({self.os_version}, {self.cpu_architecture})")
        if self.is_apple_silicon:
            lines.append("Hardware: Apple Silicon (ARM64)")
        if self.hypervisor_name:
            lines.append(f"Hypervisor: {self.hypervisor_name.capitalize()} (Version: {self.hypervisor_version or 'Unknown'})")
        lines.append("")

        # Group by category
        categories: Dict[str, List[CheckItem]] = {}
        for c in self.checks:
            categories.setdefault(c.category, []).append(c)

        for cat_name, items in categories.items():
            lines.append(f"{BOLD}[{cat_name}]{RESET}")
            for item in items:
                if item.status == "PASS":
                    icon = f"{GREEN}✓ PASS{RESET}"
                elif item.status == "WARN":
                    icon = f"{YELLOW}⚠ WARN{RESET}"
                else:
                    icon = f"{RED}✗ FAIL{RESET}"

                lines.append(f"  {icon} {item.name}: {item.message}")
                if item.remediation:
                    lines.append(f"       {YELLOW}Remediation:{RESET} {item.remediation}")
            lines.append("")

        status_line = (
            f"Result: {self.passed_count} passed, {self.warn_count} warnings, {self.fail_count} failures"
        )
        if self.is_healthy:
            lines.append(f"{BOLD}{GREEN}✓ SYSTEM IS READY FOR MCP OPERATION{RESET} ({status_line})")
        else:
            lines.append(f"{BOLD}{RED}✗ SYSTEM HAS ISSUES REQUIRING ATTENTION{RESET} ({status_line})")

        return "\n".join(lines)


class Doctor:
    """Performs pre-flight checks across host, hypervisor, and runtime dependencies."""

    def __init__(self) -> None:
        self.host = get_host_adapter()
        self.hypervisor = get_hypervisor_adapter()

    def run_all_checks(self) -> DoctorReport:
        """Run all diagnostic checks and assemble DoctorReport."""
        ver, build, series = self.hypervisor.get_version_and_build()
        ver_str = ver or "Unknown"
        if build:
            ver_str += f" (build {build})"

        report = DoctorReport(
            os_name=self.host.platform_name,
            os_version=f"{platform.system()} {platform.release()}",
            cpu_architecture=getattr(self.host, "cpu_architecture", platform.machine().lower()),
            is_apple_silicon=getattr(self.host, "is_apple_silicon", False),
            hypervisor_name=self.hypervisor.hypervisor_family,
            hypervisor_version=ver_str,
        )

        self._check_python_environment(report)
        self._check_python_packages(report)
        self._check_hypervisor_installation(report)
        self._check_hypervisor_binaries(report)
        self._check_services(report)
        self._check_desktop_gui(report)
        self._check_credentials(report)
        self._check_container_companion(report)

        return report

    def _check_python_environment(self, report: DoctorReport) -> None:
        """Check Python version and virtual environment."""
        major, minor = sys.version_info.major, sys.version_info.minor
        is_supported = (major == 3 and minor >= 10)
        
        if is_supported:
            report.checks.append(CheckItem(
                name="Python Version",
                category="Runtime Environment",
                status="PASS",
                message=f"Python {platform.python_version()} is supported (>= 3.10).",
                details={"version": platform.python_version()}
            ))
        else:
            report.checks.append(CheckItem(
                name="Python Version",
                category="Runtime Environment",
                status="FAIL",
                message=f"Python {platform.python_version()} is not supported. Requires Python 3.10+.",
                remediation="Install Python 3.10, 3.11, 3.12, or 3.13 from python.org or your package manager.",
                details={"version": platform.python_version()}
            ))

        # Check virtual environment
        in_venv = (sys.prefix != sys.base_prefix) or ("VIRTUAL_ENV" in os.environ)
        if in_venv:
            report.checks.append(CheckItem(
                name="Virtual Environment",
                category="Runtime Environment",
                status="PASS",
                message=f"Running inside virtual environment: {sys.prefix}",
                details={"prefix": sys.prefix}
            ))
        else:
            report.checks.append(CheckItem(
                name="Virtual Environment",
                category="Runtime Environment",
                status="WARN",
                message="Running directly in system Python environment.",
                remediation="Recommended: Install inside a dedicated virtual environment (python -m venv .venv).",
                details={"prefix": sys.prefix}
            ))

    def _check_python_packages(self, report: DoctorReport) -> None:
        """Check required Python dependencies."""
        required_pkgs = ["mcp", "pydantic", "pydantic_settings"]
        missing_pkgs = []

        for pkg in required_pkgs:
            if importlib.util.find_spec(pkg) is None:
                missing_pkgs.append(pkg)

        if not missing_pkgs:
            report.checks.append(CheckItem(
                name="Python Dependencies",
                category="Runtime Environment",
                status="PASS",
                message="All required Python packages (mcp, pydantic, pydantic_settings) are installed.",
            ))
        else:
            report.checks.append(CheckItem(
                name="Python Dependencies",
                category="Runtime Environment",
                status="FAIL",
                message=f"Missing required packages: {', '.join(missing_pkgs)}",
                remediation=f"Run: pip install {' '.join(missing_pkgs)}",
                details={"missing": missing_pkgs}
            ))

    def _check_hypervisor_installation(self, report: DoctorReport) -> None:
        """Check if hypervisor directory is detected."""
        install_dir = self.hypervisor.resolve_install_directory()
        if install_dir and install_dir.exists():
            report.checks.append(CheckItem(
                name="Hypervisor Installation",
                category="Hypervisor Discovery",
                status="PASS",
                message=f"Detected {self.hypervisor.hypervisor_family} at: {install_dir}",
                details={"path": str(install_dir), "version": report.hypervisor_version}
            ))
        else:
            report.checks.append(CheckItem(
                name="Hypervisor Installation",
                category="Hypervisor Discovery",
                status="FAIL",
                message=f"VMware installation not found. Platform: {self.host.platform_name}.",
                remediation=(
                    "Install VMware Workstation Pro (Windows/Linux) or VMware Fusion (macOS), "
                    "or set VMWARE_INSTALL_PATH environment variable."
                )
            ))

    def _check_hypervisor_binaries(self, report: DoctorReport) -> None:
        """Check presence of core hypervisor binaries."""
        critical_binaries = ["vmrun"]
        optional_binaries = ["vmcli", "vmrest", "vmware-vdiskmanager", "dictTool"]

        for b_name in critical_binaries:
            b_path = self.hypervisor.get_binary_path(b_name)
            if b_path and b_path.exists():
                report.checks.append(CheckItem(
                    name=f"Binary: {b_name}",
                    category="Hypervisor Discovery",
                    status="PASS",
                    message=f"Found: {b_path}",
                    details={"path": str(b_path)}
                ))
            else:
                report.checks.append(CheckItem(
                    name=f"Binary: {b_name}",
                    category="Hypervisor Discovery",
                    status="FAIL",
                    message=f"Critical CLI utility '{b_name}' not found.",
                    remediation=f"Ensure VMware is properly installed and '{b_name}' is in PATH or VMware directory."
                ))

        for b_name in optional_binaries:
            b_path = self.hypervisor.get_binary_path(b_name)
            if b_path and b_path.exists():
                report.checks.append(CheckItem(
                    name=f"Binary: {b_name}",
                    category="Hypervisor Discovery",
                    status="PASS",
                    message=f"Found: {b_path}",
                    details={"path": str(b_path)}
                ))
            else:
                report.checks.append(CheckItem(
                    name=f"Binary: {b_name}",
                    category="Hypervisor Discovery",
                    status="WARN",
                    message=f"Optional binary '{b_name}' not available. Some advanced features may be limited.",
                    remediation=f"Check VMware version. Certain utilities like dictTool/vmcli are version-dependent."
                ))

    def _check_services(self, report: DoctorReport) -> None:
        """Check hypervisor host services."""
        try:
            services = self.host.list_services()
            if services:
                running_svcs = [s.service_name for s in services if s.is_running]
                report.checks.append(CheckItem(
                    name="Hypervisor Services",
                    category="Host Services",
                    status="PASS" if running_svcs else "WARN",
                    message=f"Found {len(services)} services ({len(running_svcs)} running: {', '.join(running_svcs)}).",
                    details={"services": [s.service_name for s in services], "running": running_svcs}
                ))
            else:
                report.checks.append(CheckItem(
                    name="Hypervisor Services",
                    category="Host Services",
                    status="WARN",
                    message="No VMware background services detected.",
                    remediation="Ensure VMware background services (NAT, DHCP, Auth) are started."
                ))
        except Exception as e:
            report.checks.append(CheckItem(
                name="Hypervisor Services",
                category="Host Services",
                status="WARN",
                message=f"Could not inspect host services: {e}",
            ))

    def _check_desktop_gui(self, report: DoctorReport) -> None:
        """Check GUI automation prerequisites and permissions."""
        plat = self.host.platform_name

        if plat == "windows":
            session_id = getattr(self.host, "session_id", None)
            if session_id == 0:
                report.checks.append(CheckItem(
                    name="Windows Desktop Session",
                    category="GUI Automation",
                    status="WARN",
                    message="Running in Session 0 (non-interactive service session). Direct Win32 GUI automation unavailable.",
                    remediation="Run the Windows Host Bridge in an interactive desktop user session (Session 1+)."
                ))
            else:
                report.checks.append(CheckItem(
                    name="Windows Desktop Session",
                    category="GUI Automation",
                    status="PASS",
                    message=f"Running in interactive user session (Session ID: {session_id if session_id is not None else 'Active'}).",
                ))

            if self.host.is_desktop_locked():
                report.checks.append(CheckItem(
                    name="Desktop Lock State",
                    category="GUI Automation",
                    status="WARN",
                    message="Desktop is currently locked. Input injection will be blocked until unlocked.",
                    remediation="Unlock the host desktop."
                ))
            else:
                report.checks.append(CheckItem(
                    name="Desktop Lock State",
                    category="GUI Automation",
                    status="PASS",
                    message="Desktop is unlocked and interactive.",
                ))

        elif plat == "linux":
            display_server = getattr(self.host, "display_server", "headless")
            report.checks.append(CheckItem(
                name="Linux Display Server",
                category="GUI Automation",
                status="PASS" if display_server in ("x11", "wayland") else "WARN",
                message=f"Detected display server: {display_server}",
                details={"display_server": display_server}
            ))

            if display_server == "x11":
                has_xdotool = bool(shutil.which("xdotool"))
                report.checks.append(CheckItem(
                    name="X11 Automation (xdotool)",
                    category="GUI Automation",
                    status="PASS" if has_xdotool else "WARN",
                    message="xdotool is available." if has_xdotool else "xdotool not found in PATH.",
                    remediation="Install xdotool: sudo apt install xdotool / sudo dnf install xdotool"
                ))
            elif display_server == "wayland":
                has_ydotool = bool(shutil.which("ydotool"))
                report.checks.append(CheckItem(
                    name="Wayland Automation (ydotool)",
                    category="GUI Automation",
                    status="PASS" if has_ydotool else "WARN",
                    message="ydotool is available." if has_ydotool else "ydotool not found in PATH.",
                    remediation="Install ydotool and ensure ydotoold daemon has access to /dev/uinput."
                ))

        elif plat == "darwin":
            has_ax = getattr(self.host, "has_accessibility_permission", lambda: False)()
            report.checks.append(CheckItem(
                name="macOS Accessibility Permission",
                category="GUI Automation",
                status="PASS" if has_ax else "WARN",
                message="Accessibility permission granted." if has_ax else "Accessibility permission not granted.",
                remediation=(
                    "Grant Accessibility permission to Terminal/IDE in: "
                    "System Settings > Privacy & Security > Accessibility."
                )
            ))

            has_rec = getattr(self.host, "has_screen_recording_permission", lambda: False)()
            report.checks.append(CheckItem(
                name="macOS Screen Recording Permission",
                category="GUI Automation",
                status="PASS" if has_rec else "WARN",
                message="Screen Recording permission granted." if has_rec else "Screen Recording permission not granted.",
                remediation=(
                    "Grant Screen Recording permission to Terminal/IDE in: "
                    "System Settings > Privacy & Security > Screen Recording."
                )
            ))

            has_cliclick = bool(shutil.which("cliclick"))
            report.checks.append(CheckItem(
                name="macOS Mouse Automation (cliclick)",
                category="GUI Automation",
                status="PASS" if has_cliclick else "WARN",
                message="cliclick is available." if has_cliclick else "cliclick not found in PATH (AppleScript fallback active).",
                remediation="Optional: Install cliclick for precise coordinate clicks: brew install cliclick"
            ))

    def _check_credentials(self, report: DoctorReport) -> None:
        """Check credential vault storage backend."""
        plat = self.host.platform_name
        if plat == "windows":
            report.checks.append(CheckItem(
                name="Credential Storage",
                category="Security & Storage",
                status="PASS",
                message="Windows Credential Manager / DPAPI vault available.",
            ))
        elif plat == "darwin":
            has_security = bool(shutil.which("security"))
            report.checks.append(CheckItem(
                name="Credential Storage",
                category="Security & Storage",
                status="PASS" if has_security else "WARN",
                message="macOS Keychain Services ('security') available." if has_security else "Falling back to encrypted vault.",
            ))
        elif plat == "linux":
            has_secret_tool = bool(shutil.which("secret-tool"))
            report.checks.append(CheckItem(
                name="Credential Storage",
                category="Security & Storage",
                status="PASS" if has_secret_tool else "WARN",
                message="Secret Service API ('secret-tool') available." if has_secret_tool else "Falling back to machine-id encrypted vault.",
                remediation="Optional: Install libsecret-tools for system keyring integration: sudo apt install libsecret-tools"
            ))

    def _check_container_companion(self, report: DoctorReport) -> None:
        """Check Docker environment and host companion readiness."""
        has_docker = bool(shutil.which("docker"))
        is_container = os.path.exists("/.dockerenv") or os.environ.get("VMWARE_MCP_DEPLOYMENT_MODE") == "docker"

        if is_container:
            bridge_token = os.environ.get("VMWARE_BRIDGE_TOKEN")
            report.checks.append(CheckItem(
                name="Docker Companion Mode",
                category="Deployment Topologies",
                status="PASS" if bridge_token else "WARN",
                message="Running inside Docker container." + (" Bridge token is configured." if bridge_token else " No bridge token configured."),
                remediation="Ensure Host Bridge daemon is running on host with paired token for host GUI operations."
            ))
        else:
            report.checks.append(CheckItem(
                name="Docker Availability",
                category="Deployment Topologies",
                status="PASS" if has_docker else "WARN",
                message="Docker CLI is available on host." if has_docker else "Docker CLI not detected (Native deployment is unaffected).",
            ))


def run_doctor(output_json: bool = False, use_color: bool = True) -> int:
    """Entry point for running doctor checks from CLI."""
    doctor = Doctor()
    report = doctor.run_all_checks()

    if output_json:
        import json
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.render_text(use_color=use_color))

    return 0 if report.is_healthy else 1


if __name__ == "__main__":
    sys.exit(run_doctor())
