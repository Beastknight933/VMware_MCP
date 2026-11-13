"""
Native Linux Host Operating System Adapter.
Integrates with systemd, D-Bus, /proc, loginctl, iproute2, Secret Service, and Linux package managers.
"""

import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from vmware_mcp.host.base import HostOSAdapter, HostSessionInfo, ServiceStatus
from vmware_mcp.logging import logger


class LinuxHostAdapter(HostOSAdapter):
    """
    Host adapter implementation for Linux systems.
    Supports systemd services, X11 and Wayland sessions, iproute2 networking,
    Secret Service credentials, and dpkg/rpm/pacman package management.
    """

    KNOWN_LINUX_SERVICES = [
        ("vmware.service", "VMware Hypervisor Core & Kernel Modules", True),
        ("vmware-networks.service", "VMware Virtual Networking & DHCP/NAT", True),
        ("vmware-usbarbitrator.service", "VMware USB Arbitrator Daemon", False),
        ("vmware-authd.service", "VMware Authorization Daemon", False),
    ]

    @property
    def platform_name(self) -> str:
        return "linux"

    def get_session_info(self) -> HostSessionInfo:
        """
        Inspect Linux user session using environment variables, /proc, and loginctl.
        Identifies display server (X11 vs Wayland) and desktop environment (GNOME vs KDE vs other).
        """
        session_id_str = os.environ.get("XDG_SESSION_ID", "0")
        try:
            session_id = int(session_id_str)
        except ValueError:
            session_id = 1 if session_id_str else 0

        # Session type: 'wayland', 'x11', 'tty', or derive from env
        session_type = os.environ.get("XDG_SESSION_TYPE", "").lower()
        wayland_disp = os.environ.get("WAYLAND_DISPLAY")
        x11_disp = os.environ.get("DISPLAY")

        if not session_type:
            if wayland_disp:
                session_type = "wayland"
            elif x11_disp:
                session_type = "x11"
            else:
                session_type = "headless"

        # Desktop environment: 'gnome', 'kde', 'xfce', etc.
        current_desktop = (os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "").lower()
        if "kde" in current_desktop or "plasma" in current_desktop:
            desktop_env = "kde"
        elif "gnome" in current_desktop:
            desktop_env = "gnome"
        elif "xfce" in current_desktop:
            desktop_env = "xfce"
        elif session_type == "headless":
            desktop_env = "headless"
        else:
            desktop_env = current_desktop or "unknown"

        # Interactive if we have an active display server attached
        is_interactive = bool(wayland_disp or x11_disp or session_type in ("x11", "wayland"))
        is_locked = self.is_desktop_locked()

        user = os.environ.get("USER", os.environ.get("LOGNAME", getpass.getuser()))

        return HostSessionInfo(
            session_id=session_id,
            user=user,
            is_interactive=is_interactive,
            is_locked=is_locked,
            session_type=session_type,
            desktop_environment=desktop_env,
            display=x11_disp,
            wayland_display=wayland_disp,
        )

    def is_interactive(self) -> bool:
        """Check if running within an interactive Linux graphical session."""
        return bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))

    def is_desktop_locked(self) -> bool:
        """
        Check if the Linux desktop is locked.
        Queries loginctl session LockedHint, or D-Bus screensaver interfaces (GNOME, KDE, FreeDesktop).
        """
        # 1. loginctl check
        loginctl_path = shutil.which("loginctl")
        if loginctl_path:
            session_id = os.environ.get("XDG_SESSION_ID")
            cmd = [loginctl_path, "show-session"]
            if session_id:
                cmd.append(session_id)
            cmd.extend(["-p", "LockedHint"])
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=2.0)
                if res.returncode == 0 and "LockedHint=yes" in res.stdout:
                    return True
                elif res.returncode == 0 and "LockedHint=no" in res.stdout:
                    return False
            except Exception:
                pass

        # 2. D-Bus screensaver check via dbus-send or gdbus
        dbus_send = shutil.which("dbus-send")
        if dbus_send:
            # Query org.freedesktop.ScreenSaver /ScreenSaver org.freedesktop.ScreenSaver.GetActive
            try:
                res = subprocess.run(
                    [
                        dbus_send,
                        "--session",
                        "--dest=org.freedesktop.ScreenSaver",
                        "--type=method_call",
                        "--print-reply=literal",
                        "/ScreenSaver",
                        "org.freedesktop.ScreenSaver.GetActive",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
                if res.returncode == 0 and "boolean true" in res.stdout.lower():
                    return True
                elif res.returncode == 0 and "boolean false" in res.stdout.lower():
                    return False
            except Exception:
                pass

            # Query org.gnome.ScreenSaver /org/gnome/ScreenSaver org.gnome.ScreenSaver.GetActive
            try:
                res = subprocess.run(
                    [
                        dbus_send,
                        "--session",
                        "--dest=org.gnome.ScreenSaver",
                        "--type=method_call",
                        "--print-reply=literal",
                        "/org/gnome/ScreenSaver",
                        "org.gnome.ScreenSaver.GetActive",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
                if res.returncode == 0 and "boolean true" in res.stdout.lower():
                    return True
                elif res.returncode == 0 and "boolean false" in res.stdout.lower():
                    return False
            except Exception:
                pass

        return False

    def query_service(self, service_name: str, display_name: str = "", is_essential: bool = False) -> ServiceStatus:
        """
        Inspect Linux service status via systemctl, with fallback to /etc/init.d.
        """
        clean_name = service_name if service_name.endswith(".service") else f"{service_name}.service"
        display = display_name or service_name
        systemctl = shutil.which("systemctl")

        if systemctl:
            try:
                res = subprocess.run(
                    [systemctl, "is-active", clean_name],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                status_str = res.stdout.strip().upper()
                is_running = status_str == "ACTIVE"
                if not status_str or "NOT FOUND" in res.stderr.upper() or res.returncode == 4:
                    status_str = "NOT_INSTALLED"

                return ServiceStatus(
                    service_name=clean_name,
                    display_name=display,
                    status=status_str,
                    is_running=is_running,
                    is_essential=is_essential,
                )
            except Exception as e:
                logger.debug(f"systemctl query failed for {clean_name}: {e}")

        # SysVinit / OpenRC fallback (/etc/init.d/)
        base_name = clean_name.replace(".service", "")
        init_script = Path(f"/etc/init.d/{base_name}")
        if init_script.is_file():
            try:
                res = subprocess.run([str(init_script), "status"], capture_output=True, text=True, timeout=3.0)
                is_running = res.returncode == 0
                status_str = "RUNNING" if is_running else "STOPPED"
                return ServiceStatus(
                    service_name=clean_name,
                    display_name=display,
                    status=status_str,
                    is_running=is_running,
                    is_essential=is_essential,
                )
            except Exception:
                pass

        return ServiceStatus(
            service_name=clean_name,
            display_name=display,
            status="NOT_INSTALLED",
            is_running=False,
            is_essential=is_essential,
        )

    def list_services(self) -> List[ServiceStatus]:
        """List standard VMware services on Linux."""
        results: List[ServiceStatus] = []
        for name, display, essential in self.KNOWN_LINUX_SERVICES:
            results.append(self.query_service(name, display, essential))
        return results

    async def get_host_network_adapters(self) -> Dict[str, Dict[str, Any]]:
        """
        Query Linux host VMnet adapters using ip -json addr show or /sys/class/net.
        Returns: { 'vmnet1': {'alias': 'vmnet1', 'ip': '192.168.1.1', 'mac': '...', 'status': 'UP'}, ... }
        """
        from vmware_mcp.process import process_runner

        adapters: Dict[str, Dict[str, Any]] = {}
        ip_bin = shutil.which("ip")

        if ip_bin:
            res = await process_runner.run([ip_bin, "-json", "addr", "show"], timeout=5.0)
            if res.exit_code == 0 and res.stdout.strip():
                try:
                    data = json.loads(res.stdout)
                    for item in data:
                        ifname = item.get("ifname", "")
                        m = re.search(r"vmnet(\d+)", ifname, re.IGNORECASE)
                        if m:
                            key = f"vmnet{m.group(1)}".lower()
                            mac = item.get("address", "").lower()
                            operstate = item.get("operstate", "UNKNOWN").upper()
                            ip = None
                            for addr_info in item.get("addr_info", []):
                                if addr_info.get("family") == "inet":
                                    ip = addr_info.get("local")
                                    break
                            adapters[key] = {
                                "alias": ifname,
                                "mac": mac,
                                "status": operstate,
                                "ip": ip,
                            }
                    if adapters:
                        return adapters
                except Exception as e:
                    logger.debug(f"Failed to parse ip -json output: {e}")

        # Fallback: inspect /sys/class/net/
        sysfs_net = Path("/sys/class/net")
        if sysfs_net.is_dir():
            for iface in sysfs_net.iterdir():
                m = re.search(r"^vmnet(\d+)$", iface.name, re.IGNORECASE)
                if m:
                    key = f"vmnet{m.group(1)}".lower()
                    mac = ""
                    mac_file = iface / "address"
                    if mac_file.is_file():
                        try:
                            mac = mac_file.read_text().strip().lower()
                        except Exception:
                            pass
                    operstate = "UNKNOWN"
                    state_file = iface / "operstate"
                    if state_file.is_file():
                        try:
                            operstate = state_file.read_text().strip().upper()
                        except Exception:
                            pass
                    adapters[key] = {
                        "alias": iface.name,
                        "mac": mac,
                        "status": operstate,
                        "ip": None,
                    }

        return adapters

    def detect_packages(self) -> Dict[str, Any]:
        """
        Detect installed VMware packages across dpkg, rpm, and pacman.
        """
        # 1. dpkg (Debian / Ubuntu)
        if shutil.which("dpkg"):
            try:
                res = subprocess.run(
                    ["dpkg", "-s", "vmware-workstation"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    version = ""
                    for line in res.stdout.splitlines():
                        if line.startswith("Version:"):
                            version = line.split(":", 1)[1].strip()
                    return {
                        "manager": "dpkg",
                        "package": "vmware-workstation",
                        "installed": True,
                        "version": version,
                    }
            except Exception:
                pass

        # 2. rpm (Fedora / RHEL / openSUSE)
        if shutil.which("rpm"):
            try:
                res = subprocess.run(
                    ["rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}", "VMwareWorkstation"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    return {
                        "manager": "rpm",
                        "package": "VMwareWorkstation",
                        "installed": True,
                        "version": res.stdout.strip(),
                    }
            except Exception:
                pass

        # 3. pacman (Arch Linux / CachyOS / Manjaro)
        if shutil.which("pacman"):
            try:
                res = subprocess.run(
                    ["pacman", "-Q", "vmware-workstation"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    parts = res.stdout.strip().split()
                    ver = parts[1] if len(parts) > 1 else ""
                    return {
                        "manager": "pacman",
                        "package": "vmware-workstation",
                        "installed": True,
                        "version": ver,
                    }
            except Exception:
                pass

        # 4. Check /etc/vmware/config directly
        cfg_file = Path("/etc/vmware/config")
        if cfg_file.is_file():
            try:
                content = cfg_file.read_text(encoding="utf-8", errors="replace")
                m = re.search(r'player\.product\.version\s*=\s*"([^"]+)"', content)
                if m:
                    return {
                        "manager": "bundle_installer",
                        "package": "vmware-workstation",
                        "installed": True,
                        "version": m.group(1),
                    }
            except Exception:
                pass

        return {
            "manager": "none",
            "package": "vmware-workstation",
            "installed": False,
            "version": None,
        }

    def get_credential(self, service: str, account: str) -> Optional[str]:
        """
        Retrieve credential using Secret Service (via secret-tool or keyring)
        with fallback to machine-encrypted vault.
        """
        secret_tool = shutil.which("secret-tool")
        if secret_tool:
            try:
                res = subprocess.run(
                    [secret_tool, "lookup", "service", service, "account", account],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0 and res.stdout:
                    return res.stdout.strip()
            except Exception:
                pass

        # Keyring library check
        try:
            import keyring
            secret = keyring.get_password(service, account)
            if secret:
                return secret
        except Exception:
            pass

        # Fallback to local encrypted vault
        from vmware_mcp.guest.credentials import CredentialVault
        cred = CredentialVault.get_credential(profile_name=account)
        return cred.get("password") if cred else None

    def store_credential(self, service: str, account: str, secret: str) -> bool:
        """
        Store credential using Secret Service or fallback vault.
        """
        secret_tool = shutil.which("secret-tool")
        if secret_tool:
            try:
                res = subprocess.run(
                    [secret_tool, "store", "--label", f"{service} ({account})", "service", service, "account", account],
                    input=secret,
                    text=True,
                    capture_output=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    return True
            except Exception:
                pass

        try:
            import keyring
            keyring.set_password(service, account, secret)
            return True
        except Exception:
            pass

        from vmware_mcp.guest.credentials import CredentialVault
        CredentialVault.store_credential(profile_name=account, username=account, password=secret)
        return True

    def delete_credential(self, service: str, account: str) -> bool:
        """
        Delete credential from Secret Service or fallback vault.
        """
        secret_tool = shutil.which("secret-tool")
        if secret_tool:
            try:
                subprocess.run(
                    [secret_tool, "clear", "service", service, "account", account],
                    capture_output=True,
                    timeout=3.0,
                )
                return True
            except Exception:
                pass

        try:
            import keyring
            keyring.delete_password(service, account)
            return True
        except Exception:
            pass

        from vmware_mcp.guest.credentials import CredentialVault
        return CredentialVault.remove_credential(profile_name=account)
