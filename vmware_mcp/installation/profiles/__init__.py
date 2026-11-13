"""
Distribution Profile Registry for Automated OS Installation.
"""

from typing import Dict, Type
from vmware_mcp.installation.models import DistroProfile
from vmware_mcp.installation.profiles.cachyos_arch import CachyOSArchProfile
from vmware_mcp.installation.profiles.debian import DebianProfile
from vmware_mcp.installation.profiles.fedora import FedoraProfile
from vmware_mcp.installation.profiles.ubuntu import UbuntuProfile
from vmware_mcp.installation.profiles.windows import WindowsProfile


PROFILE_MAP: Dict[DistroProfile, Type] = {
    DistroProfile.UBUNTU: UbuntuProfile,
    DistroProfile.DEBIAN: DebianProfile,
    DistroProfile.FEDORA: FedoraProfile,
    DistroProfile.CACHYOS: CachyOSArchProfile,
    DistroProfile.ARCH: CachyOSArchProfile,
    DistroProfile.WINDOWS_11: WindowsProfile,
    DistroProfile.WINDOWS_SERVER: WindowsProfile,
}


def get_profile(distro: DistroProfile):
    """Retrieve profile handler class for requested distribution."""
    profile_cls = PROFILE_MAP.get(distro)
    if not profile_cls:
        raise ValueError(f"Unsupported distribution profile: {distro}")
    return profile_cls
