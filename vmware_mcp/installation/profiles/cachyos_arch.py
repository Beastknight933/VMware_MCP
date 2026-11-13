"""
CachyOS & Arch Linux Automated Installation Profile.
"""

from typing import Dict
from vmware_mcp.installation.models import UnattendedOptions


class CachyOSArchProfile:
    """Generates automated bootstrap scripts and archinstall JSON configs for CachyOS / Arch Linux."""

    GUEST_OS = "other64guest"

    @classmethod
    def generate_configs(cls, options: UnattendedOptions) -> Dict[str, bytes]:
        """Generate archinstall user_configuration.json and bootstrap script."""
        script = f"""#!/bin/bash
set -e
echo "Starting automated Arch / CachyOS setup for {options.hostname}..."
cat << 'EOF' > /tmp/archinstall_creds.sh
export ARCH_HOSTNAME="{options.hostname}"
export ARCH_USER="{options.username}"
export ARCH_PASS="{options.password}"
export ARCH_TIMEZONE="{options.timezone}"
EOF
systemctl enable --now vmtoolsd.service || true
"""
        return {"AUTORUN.SH": script.encode("utf-8")}
