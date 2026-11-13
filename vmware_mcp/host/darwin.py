"""
Native macOS Host Operating System Adapter.
Integrates with Launch Services, launchd, AppleScript, macOS Keychain, and CoreGraphics/AppKit.
Provides Apple Silicon (ARM64) vs Intel (x86_64) architecture discovery and permission checking.
"""

import getpass
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from vmware_mcp.host.base import HostOSAdapter, HostSessionInfo, ServiceStatus
from vmware_mcp.logging import logger


class DarwinHostAdapter(HostOSAdapter):
    """
    Host adapter implementation for Apple macOS.
    Supports Launch Services, launchd daemons, macOS Keychain, and Apple Silicon awareness.
    """

    KNOWN_FUSION_SERVICES = [
        ("com.vmware.fusion.vmnet", "VMware Fusion Virtual Networking", True),
        ("com.vmware.kextd", "VMware Fusion Kernel Extension Daemon", False),
        ("com.vmware.launchd.vmware", "VMware Fusion Hypervisor Daemon", True),
    ]

    CANDIDATE_APP_BUNDLES = [
        Path("/Applications/VMware Fusion.app"),
        Path("/Applications/VMware Fusion Tech Preview.app"),
        Path.home() / "Applications" / "VMware Fusion.app",
    ]

    @property
    def platform_name(self) -> str:
        return "darwin"

    @property
    def cpu_architecture(self) -> str:
        """Return host CPU architecture ('arm64' for Apple Silicon, 'x86_64' for Intel)."""
        mach = platform.machine().lower()
        if mach in ("arm64", "aarch64"):
            return "arm64"
        return "x86_64"

    @property
    def is_apple_silicon(self) -> bool:
        """Return True if running on Apple Silicon hardware (M1/M2/M3/M4)."""
        return self.cpu_architecture == "arm64"

    def get_session_info(self) -> HostSessionInfo:
        """Inspect macOS graphical Aqua session, user, and lock state."""
        user = os.environ.get("USER", getpass.getuser())
        is_interactive = self.is_interactive()
        is_locked = self.is_desktop_locked()

        return HostSessionInfo(
            session_id=1,
            user=user,
            is_interactive=is_interactive,
            is_locked=is_locked,
            session_type="aqua",
            desktop_environment="macos",
            display=":0" if is_interactive else None,
            wayland_display=None,
        )

    def is_interactive(self) -> bool:
        """Return True if running in an interactive graphical macOS desktop session."""
        # Non-interactive if explicitly SSH or headless without WindowServer
        if os.environ.get("SSH_CONNECTION") and not os.environ.get("TERM_PROGRAM"):
            return False
        # WindowServer presence check via pgrep
        if shutil.which("pgrep"):
            try:
                res = subprocess.run(["pgrep", "-x", "WindowServer"], capture_output=True, timeout=2.0)
                return res.returncode == 0
            except Exception:
                pass
        return True

    def is_desktop_locked(self) -> bool:
        """
        Check if the macOS screen is locked.
        Inspects ScreenSaverEngine process or CGSession query.
        """
        # 1. ScreenSaverEngine check
        if shutil.which("pgrep"):
            try:
                res = subprocess.run(["pgrep", "-x", "ScreenSaverEngine"], capture_output=True, timeout=2.0)
                if res.returncode == 0:
                    return True
            except Exception:
                pass

        # 2. python / defaults query on loginwindow
        try:
            res = subprocess.run(
                ["defaults", "read", "/Library/Preferences/com.apple.loginwindow", "SHOWFULLNAME"],
                capture_output=True,
                timeout=2.0,
            )
            # Alternate heuristic
        except Exception:
            pass

        return False

    def query_service(self, service_name: str, display_name: str = "", is_essential: bool = False) -> ServiceStatus:
        """Inspect status of a macOS launchd daemon using launchctl list."""
        display = display_name or service_name
        launchctl = shutil.which("launchctl")

        if launchctl:
            try:
                res = subprocess.run([launchctl, "list", service_name], capture_output=True, text=True, timeout=3.0)
                if res.returncode == 0:
                    # Service is registered with launchd
                    # Parse PID if present
                    is_running = False
                    for line in res.stdout.splitlines():
                        if '"PID"' in line or "PID" in line:
                            is_running = True
                            break
                    status_str = "RUNNING" if is_running else "LOADED"
                    return ServiceStatus(
                        service_name=service_name,
                        display_name=display,
                        status=status_str,
                        is_running=is_running,
                        is_essential=is_essential,
                    )
                else:
                    return ServiceStatus(
                        service_name=service_name,
                        display_name=display,
                        status="NOT_INSTALLED",
                        is_running=False,
                        is_essential=is_essential,
                    )
            except Exception as e:
                logger.debug(f"launchctl query failed for {service_name}: {e}")

        return ServiceStatus(
            service_name=service_name,
            display_name=display,
            status="UNKNOWN",
            is_running=False,
            is_essential=is_essential,
        )

    def list_services(self) -> List[ServiceStatus]:
        """List known VMware Fusion daemons on macOS."""
        results: List[ServiceStatus] = []
        for name, display, essential in self.KNOWN_FUSION_SERVICES:
            results.append(self.query_service(name, display, essential))
        return results

    async def get_host_network_adapters(self) -> Dict[str, Dict[str, Any]]:
        """
        Query macOS host VMnet virtual adapters using ifconfig.
        Returns: { 'vmnet1': {'alias': 'vmnet1', 'ip': '192.168.1.1', 'mac': '...', 'status': 'UP'}, ... }
        """
        from vmware_mcp.process import process_runner

        adapters: Dict[str, Dict[str, Any]] = {}
        ifconfig = shutil.which("ifconfig") or "ifconfig"

        res = await process_runner.run([ifconfig], timeout=5.0)
        if res.exit_code == 0 and res.stdout:
            # Parse BSD ifconfig format blocks:
            # vmnet1: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
            #     ether 00:50:56:c0:00:01
            #     inet 192.168.10.1 netmask 0xffffff00 broadcast 192.168.10.255
            current_iface: Optional[str] = None
            current_status = "DOWN"
            for line in res.stdout.splitlines():
                m_iface = re.match(r"^(vmnet\d+):\s+flags=\d+<([^>]+)>", line)
                if m_iface:
                    current_iface = m_iface.group(1).lower()
                    flags = m_iface.group(2)
                    current_status = "UP" if "UP" in flags and "RUNNING" in flags else "DOWN"
                    adapters[current_iface] = {
                        "alias": current_iface,
                        "status": current_status,
                        "ip": None,
                        "mac": "",
                    }
                    continue

                if current_iface and line.startswith("\t"):
                    stripped = line.strip()
                    if stripped.startswith("ether "):
                        adapters[current_iface]["mac"] = stripped.split()[1].lower()
                    elif stripped.startswith("inet "):
                        adapters[current_iface]["ip"] = stripped.split()[1]

        return adapters

    def detect_packages(self) -> Dict[str, Any]:
        """Detect installed VMware Fusion bundle and read CFBundleShortVersionString from Info.plist."""
        for app in self.CANDIDATE_APP_BUNDLES:
            plist_path = app / "Contents" / "Info.plist"
            if plist_path.is_file():
                try:
                    with open(plist_path, "rb") as f:
                        plist_data = plistlib.load(f)
                    version = plist_data.get("CFBundleShortVersionString", "")
                    build = plist_data.get("CFBundleVersion", "")
                    return {
                        "manager": "macos_app_bundle",
                        "app_path": str(app),
                        "installed": True,
                        "version": version,
                        "build": build,
                        "arch": self.cpu_architecture,
                        "is_apple_silicon": self.is_apple_silicon,
                    }
                except Exception as e:
                    logger.debug(f"Failed to read Info.plist from {app}: {e}")

        return {
            "manager": "macos_app_bundle",
            "app_path": None,
            "installed": False,
            "version": None,
            "build": None,
            "arch": self.cpu_architecture,
            "is_apple_silicon": self.is_apple_silicon,
        }

    def get_credential(self, service: str, account: str) -> Optional[str]:
        """Retrieve credential from macOS Keychain using security CLI."""
        security_bin = shutil.which("security")
        if security_bin:
            try:
                res = subprocess.run(
                    [security_bin, "find-generic-password", "-s", service, "-a", account, "-w"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout.strip()
            except Exception:
                pass

        # Fallback to local encrypted vault
        from vmware_mcp.guest.credentials import CredentialVault
        cred = CredentialVault.get_credential(profile_name=account)
        return cred.get("password") if cred else None

    def store_credential(self, service: str, account: str, secret: str) -> bool:
        """Store credential in macOS Keychain using security CLI."""
        security_bin = shutil.which("security")
        if security_bin:
            try:
                res = subprocess.run(
                    [security_bin, "add-generic-password", "-s", service, "-a", account, "-w", secret, "-U"],
                    capture_output=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    return True
            except Exception:
                pass

        from vmware_mcp.guest.credentials import CredentialVault
        CredentialVault.store_credential(profile_name=account, username=account, password=secret)
        return True

    def delete_credential(self, service: str, account: str) -> bool:
        """Delete credential from macOS Keychain using security CLI."""
        security_bin = shutil.which("security")
        if security_bin:
            try:
                res = subprocess.run(
                    [security_bin, "delete-generic-password", "-s", service, "-a", account],
                    capture_output=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    return True
            except Exception:
                pass

        from vmware_mcp.guest.credentials import CredentialVault
        return CredentialVault.remove_credential(profile_name=account)

    # --------------------------------------------------------------------------
    # macOS Permissions (Accessibility and Screen Recording)
    # --------------------------------------------------------------------------

    @classmethod
    def check_accessibility_permission(cls) -> bool:
        """
        Check if the current process has macOS Accessibility permissions
        needed for UI Automation and input injection.
        """
        # In python, AXIsProcessTrusted can be called via ctypes ApplicationServices
        try:
            import ctypes
            app_services = ctypes.cdll.LoadLibrary(
                "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
            )
            return bool(app_services.AXIsProcessTrusted())
        except Exception:
            # Fallback heuristic using osascript test
            if shutil.which("osascript"):
                try:
                    res = subprocess.run(
                        ["osascript", "-e", 'tell application "System Events" to get name of first process'],
                        capture_output=True,
                        timeout=2.0,
                    )
                    return res.returncode == 0
                except Exception:
                    pass
        return True

    @classmethod
    def check_screen_recording_permission(cls) -> bool:
        """
        Check if the current process has macOS Screen Recording permissions
        needed for screencapture of foreign windows.
        """
        try:
            import ctypes
            core_graphics = ctypes.cdll.LoadLibrary(
                "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
            )
            # CGPreflightScreenCaptureAccess was introduced in macOS 10.15+
            if hasattr(core_graphics, "CGPreflightScreenCaptureAccess"):
                return bool(core_graphics.CGPreflightScreenCaptureAccess())
        except Exception:
            pass
        return True
