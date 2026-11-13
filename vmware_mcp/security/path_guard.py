"""
Strict Path Validation, Canonicalization, and Directory Traversal Defense Engine.
"""

import os
from pathlib import Path
import re
from typing import List, Optional, Union

from vmware_mcp.config import get_config
from vmware_mcp.exceptions import VMwarePathTraversalError, VMwareSecurityError
from vmware_mcp.logging import logger


class PathGuard:
    """Enforces strict path hygiene, DOS device rejection, and boundary confinement."""

    # Windows reserved legacy DOS device names (CON, PRN, AUX, NUL, COM1-9, LPT1-9)
    RESERVED_DEVICE_NAMES = {
        "con", "prn", "aux", "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }

    @classmethod
    def sanitize_path(cls, path_input: Union[str, Path]) -> Path:
        """
        Validate and canonicalize a path, defending against null bytes and reserved devices.

        Raises:
            VMwareSecurityError: If null bytes, illegal characters, or DOS device names are detected.
        """
        if not path_input:
            raise VMwareSecurityError("Path parameter cannot be empty.", code="ERR_EMPTY_PATH")

        raw_str = str(path_input).strip().strip('"').strip("'")

        # 1. Null-byte injection check
        if "\x00" in raw_str:
            raise VMwareSecurityError(
                "Path contains prohibited null-byte character (\x00).",
                code="ERR_NULL_BYTE_DETECTED",
            )

        # 2. Check for reserved Windows DOS device names in any segment
        p = Path(raw_str)
        for part in p.parts:
            # Strip file extension for base comparison (e.g. 'NUL.txt' -> 'nul')
            stem = part.split(".")[0].lower()
            if stem in cls.RESERVED_DEVICE_NAMES:
                raise VMwareSecurityError(
                    f"Path contains reserved Windows device name '{part}'.",
                    code="ERR_RESERVED_DEVICE_NAME",
                )

        try:
            canonical = p.resolve()
        except Exception as e:
            raise VMwareSecurityError(
                f"Path resolution failed: {e}",
                code="ERR_PATH_RESOLUTION_FAILED",
            )

        return canonical

    @classmethod
    def validate_contained_path(
        cls,
        path_input: Union[str, Path],
        allowed_roots: Optional[List[str]] = None,
        must_exist: bool = False,
    ) -> Path:
        """
        Ensure canonical path strictly resides inside designated allowed boundary roots.

        Raises:
            VMwarePathTraversalError: If path escapes all allowed boundary roots.
            VMwareSecurityError: If must_exist is True and path does not exist.
        """
        canonical = cls.sanitize_path(path_input)
        config = get_config()

        if must_exist and not canonical.exists():
            raise VMwareSecurityError(
                f"Required path does not exist on host: {canonical}",
                code="ERR_PATH_NOT_FOUND",
            )

        if not config.enforce_path_containment:
            return canonical

        # Determine effective allowed roots
        roots = allowed_roots or config.allowed_roots or []
        effective_roots = [str(Path(r).resolve()).lower() for r in roots]

        # Always include user's home directory as safe fallback root
        home_root = str(Path.home().resolve()).lower()
        if home_root not in effective_roots:
            effective_roots.append(home_root)

        path_str = str(canonical).lower()
        is_contained = any(
            path_str == root or path_str.startswith(root + os.sep) or path_str.startswith(root + "/")
            for root in effective_roots
        )

        if not is_contained:
            logger.warning(f"Path containment violation: '{canonical}' is outside roots {effective_roots}")
            raise VMwarePathTraversalError(
                attempted_path=str(canonical),
                allowed_roots=effective_roots,
            )

        return canonical

    @classmethod
    def validate_vm_directory_containment(
        cls,
        target_file: Union[str, Path],
        vm_dir: Union[str, Path],
    ) -> Path:
        """
        Verify that an operation targeting a VM file or deletion strictly stays within that VM's directory.
        Prevents accidental deletion or modification of files outside the VM folder.
        """
        target_canonical = cls.sanitize_path(target_file)
        vm_canonical = cls.sanitize_path(vm_dir)

        if not str(target_canonical).lower().startswith(str(vm_canonical).lower()):
            raise VMwareSecurityError(
                message=f"Safety guard: Target file '{target_canonical}' is outside designated VM folder '{vm_canonical}'.",
                code="ERR_UNSAFE_VM_CONTAINMENT",
            )

        return target_canonical
