"""
Fedora & Red Hat Enterprise Linux Kickstart Automated Installation Profile.
"""

from typing import Dict
from vmware_mcp.installation.models import UnattendedOptions


class FedoraProfile:
    """Generates ks.cfg Kickstart configuration for Fedora / RHEL unattended installation."""

    GUEST_OS = "fedora-64"

    @classmethod
    def generate_configs(cls, options: UnattendedOptions) -> Dict[str, bytes]:
        """Generate ks.cfg Kickstart file."""
        ks = f"""#version=DEVEL
# Kickstart automated installation
cmdline
lang {options.locale}
keyboard us
timezone {options.timezone} --utc

network --bootproto=dhcp --device=link --activate --hostname={options.hostname}

rootpw --plaintext {options.password}
user --name={options.username} --password={options.password} --plaintext --groups=wheel

zerombr
clearpart --all --initlabel
autopart --type=plain

reboot

%packages
@^minimal-environment
open-vm-tools
{" ".join(options.custom_packages)}
%end

%post
systemctl enable sshd
systemctl enable vmtoolsd
%end
"""
        return {"KS.CFG": ks.encode("utf-8")}
