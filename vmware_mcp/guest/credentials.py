"""
Encrypted Guest OS Credential Storage and Authentication Profile Management.
Strictly isolates Guest OS credentials from Hypervisor / Host credentials.
"""

import base64
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional
from cryptography.fernet import Fernet
from pydantic import BaseModel, Field

from vmware_mcp.logging import logger


class GuestCredentialProfile(BaseModel):
    """Guest operating system authentication profile."""

    profile_name: str = Field(description="Unique profile identifier (e.g. 'default', 'cachyos_dev', 'win_admin')")
    username: str = Field(description="Username inside the guest operating system")
    os_type: str = Field(default="auto", description="Guest OS type: 'linux', 'windows', or 'auto'")
    auth_mechanism: str = Field(default="tools", description="Preferred backend: 'tools', 'ssh', 'winrm', or 'auto'")
    private_key_path: Optional[str] = Field(default=None, description="Path to SSH private key file on host")
    associated_vms: List[str] = Field(default_factory=list, description="VM display names or VMX paths bound to this profile")
    has_password: bool = Field(default=False, description="Whether this profile contains an encrypted password")


class CredentialVault:
    """
    In-memory and file-backed encrypted storage for guest OS credentials.
    Uses AES-128-CBC / HMAC-SHA256 (via Fernet) with a host-derived secret key.
    Never prints or leaks plaintext passwords in logs or JSON serializations.
    """

    _lock = threading.Lock()
    _cipher: Optional[Fernet] = None
    _encrypted_store: Dict[str, Dict[str, Any]] = {}
    _vm_binding_map: Dict[str, str] = {}  # vmx_path_lower or vm_name_lower -> profile_name

    @classmethod
    def _init_cipher(cls) -> Fernet:
        """Initialize or retrieve the Fernet cipher using host entropy across Windows and Linux."""
        if cls._cipher is None:
            import getpass
            import socket
            machine_id = ""
            for mid_path in [Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id")]:
                if mid_path.is_file():
                    try:
                        machine_id = mid_path.read_text().strip()
                        break
                    except Exception:
                        pass
            host_name = os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or socket.gethostname()
            user_name = os.environ.get("USERNAME") or os.environ.get("USER") or os.environ.get("LOGNAME") or getpass.getuser()
            seed = f"{machine_id}_{host_name}_{user_name}_VMWARE_MCP_GUEST_SALT"
            key_bytes = hashlib.sha256(seed.encode("utf-8")).digest()
            fernet_key = base64.urlsafe_b64encode(key_bytes)
            cls._cipher = Fernet(fernet_key)
        return cls._cipher

    @classmethod
    def store_credential(
        cls,
        profile_name: str,
        username: str,
        password: Optional[str] = None,
        private_key_path: Optional[str] = None,
        os_type: str = "auto",
        auth_mechanism: str = "tools",
        associated_vms: Optional[List[str]] = None,
    ) -> GuestCredentialProfile:
        """
        Encrypt and store a guest authentication profile.

        Args:
            profile_name: Profile name.
            username: Guest OS username.
            password: Plaintext password (immediately encrypted).
            private_key_path: Path to SSH private key.
            os_type: 'linux', 'windows', or 'auto'.
            auth_mechanism: 'tools', 'ssh', 'winrm', or 'auto'.
            associated_vms: List of VM identifiers bound to this profile.
        """
        cipher = cls._init_cipher()
        enc_pass = cipher.encrypt(password.encode("utf-8")) if password else None

        vms = associated_vms or []

        with cls._lock:
            cls._encrypted_store[profile_name.lower()] = {
                "profile_name": profile_name,
                "username": username,
                "encrypted_password": enc_pass,
                "private_key_path": str(Path(private_key_path).resolve()) if private_key_path else None,
                "os_type": os_type.lower(),
                "auth_mechanism": auth_mechanism.lower(),
                "associated_vms": vms,
            }

            for vm_id in vms:
                cls._vm_binding_map[vm_id.lower()] = profile_name.lower()

        logger.debug(f"Stored encrypted guest credential profile '{profile_name}' for user '{username}'")
        return GuestCredentialProfile(
            profile_name=profile_name,
            username=username,
            os_type=os_type,
            auth_mechanism=auth_mechanism,
            private_key_path=private_key_path,
            associated_vms=vms,
            has_password=enc_pass is not None,
        )

    @classmethod
    def get_credential(
        cls,
        profile_name: Optional[str] = None,
        vm_identifier: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve and decrypt a guest credential profile.

        Returns:
            Dict containing decrypted 'username', 'password', 'private_key_path', 'os_type', 'auth_mechanism'
            or None if not found.
        """
        cipher = cls._init_cipher()

        with cls._lock:
            target_profile = profile_name.lower() if profile_name else None

            # If no profile given, attempt lookup via VM binding
            if not target_profile and vm_identifier:
                target_profile = cls._vm_binding_map.get(vm_identifier.lower())

            # If still none, check if there's a 'default' profile
            if not target_profile and "default" in cls._encrypted_store:
                target_profile = "default"

            # If only 1 profile exists, use it
            if not target_profile and len(cls._encrypted_store) == 1:
                target_profile = next(iter(cls._encrypted_store.keys()))

            if not target_profile or target_profile not in cls._encrypted_store:
                return None

            rec = cls._encrypted_store[target_profile]
            dec_pass = cipher.decrypt(rec["encrypted_password"]).decode("utf-8") if rec["encrypted_password"] else None

            return {
                "profile_name": rec["profile_name"],
                "username": rec["username"],
                "password": dec_pass,
                "private_key_path": rec["private_key_path"],
                "os_type": rec["os_type"],
                "auth_mechanism": rec["auth_mechanism"],
                "associated_vms": list(rec["associated_vms"]),
            }

    @classmethod
    def list_credentials(cls) -> List[GuestCredentialProfile]:
        """List all stored guest credential profiles with passwords safely redacted."""
        profiles: List[GuestCredentialProfile] = []
        with cls._lock:
            for rec in cls._encrypted_store.values():
                profiles.append(
                    GuestCredentialProfile(
                        profile_name=rec["profile_name"],
                        username=rec["username"],
                        os_type=rec["os_type"],
                        auth_mechanism=rec["auth_mechanism"],
                        private_key_path=rec["private_key_path"],
                        associated_vms=list(rec["associated_vms"]),
                        has_password=rec["encrypted_password"] is not None,
                    )
                )
        return profiles

    @classmethod
    def remove_credential(cls, profile_name: str) -> bool:
        """Remove a guest credential profile."""
        with cls._lock:
            k = profile_name.lower()
            if k in cls._encrypted_store:
                del cls._encrypted_store[k]
                # Cleanup bindings
                cls._vm_binding_map = {vm: prof for vm, prof in cls._vm_binding_map.items() if prof != k}
                logger.debug(f"Removed guest credential profile '{profile_name}'")
                return True
            return False

    @classmethod
    def clear(cls) -> None:
        """Clear all stored credentials (primarily for test teardown)."""
        with cls._lock:
            cls._encrypted_store.clear()
            cls._vm_binding_map.clear()
