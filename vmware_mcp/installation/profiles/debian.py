"""
Debian GNU/Linux Preseed Automated Installation Profile.
"""

from typing import Dict
from vmware_mcp.installation.models import UnattendedOptions


class DebianProfile:
    """Generates preseed.cfg for Debian 11/12/Testing unattended network installation."""

    GUEST_OS = "debian12-64"

    @classmethod
    def generate_configs(cls, options: UnattendedOptions) -> Dict[str, bytes]:
        """Generate preseed.cfg for automated Debian installations."""
        preseed = f"""# Debian Automated Installation Preseed Configuration
d-i debian-installer/locale string {options.locale}
d-i keyboard-configuration/xkb-keymap select us

d-i netcfg/choose_interface select auto
d-i netcfg/get_hostname string {options.hostname}
d-i netcfg/get_domain string localdomain

d-i mirror/country string manual
d-i mirror/http/hostname string deb.debian.org
d-i mirror/http/directory string /debian
d-i mirror/http/proxy string

d-i passwd/root-login boolean true
d-i passwd/root-password password {options.password}
d-i passwd/root-password-again password {options.password}
d-i passwd/user-fullname string {options.username.capitalize()}
d-i passwd/username string {options.username}
d-i passwd/user-password password {options.password}
d-i passwd/user-password-again password {options.password}

d-i clock-setup/utc boolean true
d-i time/zone string {options.timezone}
d-i clock-setup/ntp boolean true

d-i partman-auto/method string regular
d-i partman-auto/choose_recipe select atomic
d-i partman-partitioning/confirm_write_new_label boolean true
d-i partman/choose_partition select finish
d-i partman/confirm boolean true
d-i partman/confirm_nooverwrite boolean true

tasksel tasksel/first multiselect standard, ssh-server
d-i pkgsel/include string sudo open-vm-tools {" ".join(options.custom_packages)}
d-i pkgsel/upgrade select full-upgrade

d-i finish-install/reboot_in_progress note
"""
        return {"PRESEED.CFG": preseed.encode("utf-8")}
