"""
Abstract Base Class and Models for Host Operating System Adapters.
Provides native OS integration across Windows, Linux, and macOS.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class ServiceStatus:
    """Standardized representation of a system service or daemon."""

    service_name: str
    display_name: str
    status: str  # "RUNNING", "STOPPED", "NOT_INSTALLED", "UNKNOWN"
    is_running: bool
    is_essential: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "service_name": self.service_name,
            "display_name": self.display_name,
            "status": self.status,
            "is_running": self.is_running,
            "is_essential": self.is_essential,
        }


@dataclass
class HostSessionInfo:
    """Details of the host user session and graphical desktop environment."""

    session_id: int
    user: str
    is_interactive: bool
    is_locked: bool
    session_type: str  # "x11", "wayland", "winlogon", "console", "headless"
    desktop_environment: str  # "gnome", "kde", "windows", "macos", "unknown"
    display: Optional[str] = None
    wayland_display: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "user": self.user,
            "is_interactive": self.is_interactive,
            "is_locked": self.is_locked,
            "session_type": self.session_type,
            "desktop_environment": self.desktop_environment,
            "display": self.display,
            "wayland_display": self.wayland_display,
        }


class HostOSAdapter(ABC):
    """
    Abstract interface for Host Operating System integration.
    Encapsulates process management, session inspection, service management,
    native networking, package discovery, and credential storage.
    """

    @property
    @abstractmethod
    def platform_name(self) -> str:
        """Operating system platform identifier: 'windows', 'linux', or 'darwin'."""
        pass

    @property
    def is_windows(self) -> bool:
        return self.platform_name == "windows"

    @property
    def is_linux(self) -> bool:
        return self.platform_name == "linux"

    @property
    def is_darwin(self) -> bool:
        return self.platform_name == "darwin"

    @property
    def cpu_architecture(self) -> str:
        """Return host CPU architecture ('x86_64', 'arm64', etc.)."""
        import platform
        mach = platform.machine().lower()
        if mach in ("arm64", "aarch64"):
            return "arm64"
        return "x86_64"

    @property
    def is_apple_silicon(self) -> bool:
        """Return True if host is Apple Silicon (darwin + arm64)."""
        return self.is_darwin and self.cpu_architecture == "arm64"

    @abstractmethod
    def get_session_info(self) -> HostSessionInfo:
        """Inspect host session, login state, display server, and desktop environment."""
        pass

    @abstractmethod
    def is_interactive(self) -> bool:
        """Return True if running inside an active, interactive desktop user session."""
        pass

    @abstractmethod
    def is_desktop_locked(self) -> bool:
        """Return True if the current user session desktop is locked."""
        pass

    @abstractmethod
    def query_service(self, service_name: str, display_name: str = "", is_essential: bool = False) -> ServiceStatus:
        """Inspect status of a named system service or daemon."""
        pass

    @abstractmethod
    def list_services(self) -> List[ServiceStatus]:
        """List all hypervisor-relevant host services."""
        pass

    @abstractmethod
    async def get_host_network_adapters(self) -> Dict[str, Dict[str, Any]]:
        """Query host virtual network adapters (VMnet) with IP, MAC, and status."""
        pass

    @abstractmethod
    def detect_packages(self) -> Dict[str, Any]:
        """Detect installed hypervisor packages using native package managers."""
        pass

    @abstractmethod
    def get_credential(self, service: str, account: str) -> Optional[str]:
        """Retrieve a secret from the native secure credential store."""
        pass

    @abstractmethod
    def store_credential(self, service: str, account: str, secret: str) -> bool:
        """Store a secret in the native secure credential store."""
        pass

    @abstractmethod
    def delete_credential(self, service: str, account: str) -> bool:
        """Delete a secret from the native secure credential store."""
        pass
