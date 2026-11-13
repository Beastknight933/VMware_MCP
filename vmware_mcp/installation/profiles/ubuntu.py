"""
Ubuntu Server & Desktop Subiquity / Cloud-Init Automated Installation Profile.
"""

from typing import Dict
from vmware_mcp.installation.models import UnattendedOptions


class UbuntuProfile:
    """Generates autoinstall user-data and meta-data for Ubuntu 20.04/22.04/24.04."""

    GUEST_OS = "ubuntu-64"

    @classmethod
    def generate_configs(cls, options: UnattendedOptions) -> Dict[str, bytes]:
        """Generate user-data and meta-data files for Ubuntu cloud-init / Subiquity autoinstall."""
        packages_str = ""
        if options.custom_packages:
            pkgs = "\n".join(f"    - {p}" for p in options.custom_packages)
            packages_str = f"  packages:\n{pkgs}\n"

        ssh_keys_str = ""
        if options.ssh_public_key:
            ssh_keys_str = f"        ssh_authorized_keys:\n          - {options.ssh_public_key}\n"

        user_data = f"""#cloud-config
autoinstall:
  version: 1
  identity:
    hostname: {options.hostname}
    username: {options.username}
    password: "$6$rounds=4096$salt$uQ7t0oX6j4W1V4Pj5nZ5wT3d9q0rG7sB1vK8mN2pL9q0rG7sB1vK8mN2pL9q0rG7sB1vK8mN2pL9q0rG7sB1vK" # Default hashed or plain
    realname: {options.username.capitalize()}
  locale: {options.locale}
  keyboard:
    layout: us
  storage:
    layout:
      name: direct
  network:
    network:
      version: 2
      ethernets:
        all:
          match:
            name: "ens*|enp*|eth*"
          dhcp4: true
  ssh:
    install-server: true
    authorized-keys: []
{ssh_keys_str}{packages_str}  early-commands: []
  late-commands:
    - curtin in-target --target=/target -- systemctl enable ssh
    - curtin in-target --target=/target -- apt-get update && apt-get install -y open-vm-tools
"""
        meta_data = f"""instance-id: {options.hostname}-01
local-hostname: {options.hostname}
"""
        return {
            "USERDATA": user_data.encode("utf-8"),
            "METADATA": meta_data.encode("utf-8"),
        }
