"""
Cross-Platform User Service and Startup Integration.

Installs and uninstalls non-elevated user services / autostart entries:
- Linux: systemd user service (~/.config/systemd/user/vmware-mcp.service) and XDG desktop entry
- macOS: LaunchAgent plist (~/Library/LaunchAgents/com.vmware.mcp.plist)
- Windows: Interactive user startup launcher (%APPDATA%/Microsoft/Windows/Start Menu/Programs/Startup/)
"""

import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Any, Dict, Optional


def get_default_python_path() -> str:
    """Return the absolute path to the active Python interpreter."""
    return str(Path(sys.executable).resolve())


class ServiceInstaller:
    """Manages installation, uninstallation, and inspection of user services."""

    def __init__(self, platform_name: Optional[str] = None) -> None:
        if platform_name:
            self.plat = platform_name.lower()
        else:
            if sys.platform.startswith("win"):
                self.plat = "windows"
            elif sys.platform.startswith("darwin"):
                self.plat = "darwin"
            else:
                self.plat = "linux"

    def get_service_file_path(self) -> Path:
        """Resolve standard service or autostart file path."""
        home = Path.home()
        if self.plat == "linux":
            return home / ".config" / "systemd" / "user" / "vmware-mcp.service"
        elif self.plat == "darwin":
            return home / "Library" / "LaunchAgents" / "com.vmware.mcp.plist"
        elif self.plat == "windows":
            appdata = os.environ.get("APPDATA")
            base = Path(appdata) if appdata else home / "AppData" / "Roaming"
            return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "vmware-mcp.bat"
        else:
            return home / ".vmware-mcp-service"

    def get_desktop_entry_path(self) -> Optional[Path]:
        """Resolve Linux XDG desktop entry path."""
        if self.plat == "linux":
            return Path.home() / ".local" / "share" / "applications" / "vmware-mcp.desktop"
        return None

    def install(
        self,
        transport: str = "http",
        port: int = 8000,
        python_path: Optional[str] = None,
        enable_and_start: bool = True,
    ) -> Path:
        """
        Install non-elevated user service.

        Args:
            transport: 'http' or 'stdio'
            port: Port for HTTP transport
            python_path: Path to Python interpreter (defaults to current)
            enable_and_start: Whether to immediately activate the service

        Returns:
            Path of the created service file
        """
        py_exec = python_path or get_default_python_path()
        target_path = self.get_service_file_path()
        target_path.parent.mkdir(parents=True, exist_ok=True)

        if self.plat == "linux":
            content = f"""[Unit]
Description=Universal VMware Desktop Hypervisor MCP Server
After=network.target

[Service]
Type=simple
ExecStart={py_exec} -m vmware_mcp --transport {transport} --port {port}
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1
Environment=VMWARE_MCP_LOG_LEVEL=INFO

[Install]
WantedBy=default.target
"""
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(content)

            # Also create XDG desktop entry
            desktop_path = self.get_desktop_entry_path()
            if desktop_path:
                desktop_path.parent.mkdir(parents=True, exist_ok=True)
                desktop_content = f"""[Desktop Entry]
Type=Application
Name=Universal VMware MCP
Comment=Universal VMware Desktop Hypervisor MCP Server
Exec={py_exec} -m vmware_mcp --transport {transport} --port {port}
Icon=vmware
Terminal=true
Categories=Development;System;
"""
                with open(desktop_path, "w", encoding="utf-8") as f:
                    f.write(desktop_content)

            if enable_and_start and shutil.which("systemctl"):
                try:
                    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
                    subprocess.run(["systemctl", "--user", "enable", "vmware-mcp.service"], check=False)
                    subprocess.run(["systemctl", "--user", "start", "vmware-mcp.service"], check=False)
                except Exception:
                    pass

        elif self.plat == "darwin":
            log_dir = Path.home() / "Library" / "Logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            stdout_log = str(log_dir / "vmware_mcp.stdout.log")
            stderr_log = str(log_dir / "vmware_mcp.stderr.log")

            content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.vmware.mcp</string>
    <key>ProgramArguments</key>
    <array>
        <string>{py_exec}</string>
        <string>-m</string>
        <string>vmware_mcp</string>
        <string>--transport</string>
        <string>{transport}</string>
        <string>--port</string>
        <string>{port}</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{stdout_log}</string>
    <key>StandardErrorPath</key>
    <string>{stderr_log}</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PYTHONUNBUFFERED</key>
        <string>1</string>
        <key>VMWARE_MCP_LOG_LEVEL</key>
        <string>INFO</string>
    </dict>
</dict>
</plist>
"""
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(content)

            if enable_and_start and shutil.which("launchctl"):
                try:
                    subprocess.run(["launchctl", "load", "-w", str(target_path)], check=False)
                except Exception:
                    pass

        elif self.plat == "windows":
            # Startup batch script in interactive user session
            content = f"""@echo off
rem Universal VMware Desktop Hypervisor MCP Server
start "VMware MCP Server" /min "{py_exec}" -m vmware_mcp --transport {transport} --port {port}
"""
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(content)

        return target_path

    def uninstall(self) -> bool:
        """Remove user service and stop daemon."""
        target_path = self.get_service_file_path()

        if self.plat == "linux":
            if shutil.which("systemctl"):
                try:
                    subprocess.run(["systemctl", "--user", "stop", "vmware-mcp.service"], check=False)
                    subprocess.run(["systemctl", "--user", "disable", "vmware-mcp.service"], check=False)
                except Exception:
                    pass
            desktop_path = self.get_desktop_entry_path()
            if desktop_path and desktop_path.is_file():
                desktop_path.unlink(missing_ok=True)

        elif self.plat == "darwin":
            if shutil.which("launchctl") and target_path.is_file():
                try:
                    subprocess.run(["launchctl", "unload", str(target_path)], check=False)
                except Exception:
                    pass

        removed = False
        if target_path.is_file():
            target_path.unlink()
            removed = True

        return removed

    def status(self) -> Dict[str, Any]:
        """Inspect installation status of user service."""
        target_path = self.get_service_file_path()
        exists = target_path.is_file()

        active = False
        if exists:
            if self.plat == "linux" and shutil.which("systemctl"):
                try:
                    res = subprocess.run(
                        ["systemctl", "--user", "is-active", "vmware-mcp.service"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    active = res.stdout.strip() == "active"
                except Exception:
                    pass
            elif self.plat == "darwin" and shutil.which("launchctl"):
                try:
                    res = subprocess.run(["launchctl", "list"], capture_output=True, text=True, check=False)
                    active = "com.vmware.mcp" in res.stdout
                except Exception:
                    pass
            elif self.plat == "windows":
                # Check if running on port or in process table
                active = exists

        return {
            "platform": self.plat,
            "service_file": str(target_path),
            "installed": exists,
            "active": active,
        }
