"""
Wrapper around VMware Workstation 25H2 dictTool.exe for safe dictionary manipulation.
"""

from pathlib import Path
from typing import Dict, Optional

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareBinaryNotFoundError, VMwareExecutionError
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner


class DictToolWrapper:
    """Provides atomic key-value operations using VMware's native dictTool.exe."""

    def __init__(self, dict_tool_path: Optional[Path] = None):
        if dict_tool_path:
            self.dict_tool_path = dict_tool_path
        else:
            env = EnvironmentDetector.detect()
            bin_info = env.binaries.get("dictTool.exe") or env.binaries.get("dictTool")
            if bin_info and bin_info.exists:
                self.dict_tool_path = bin_info.path
            else:
                from vmware_mcp.hypervisor import get_hypervisor_adapter
                hyp_p = get_hypervisor_adapter().get_binary_path("dictTool")
                self.dict_tool_path = hyp_p if hyp_p and hyp_p.is_file() else None

    @property
    def is_available(self) -> bool:
        """Returns True if dictTool.exe was located on the system."""
        return self.dict_tool_path is not None and self.dict_tool_path.is_file()

    def _require_tool(self) -> Path:
        if not self.is_available or not self.dict_tool_path:
            raise VMwareBinaryNotFoundError(
                "dictTool.exe",
                remediation="dictTool is included in VMware Workstation 25H2 (build 25219725+).",
            )
        return self.dict_tool_path

    async def query(self, file_path: Path, key: str) -> Optional[str]:
        """Query value of key in a dictionary file (.vmx, .vmsd, inventory.vmls)."""
        tool = self._require_tool()
        res = await process_runner.run([str(tool), "query", str(file_path), key])
        if res.exit_code != 0:
            return None

        # Output format: "key = value"
        line = res.stdout.strip()
        if "=" in line:
            _, val = line.split("=", 1)
            return val.strip().strip('"')
        return line.strip()

    async def set(self, file_path: Path, key: str, value: str) -> bool:
        """Set or add key=value in a dictionary file."""
        tool = self._require_tool()
        # dictTool set FILE KEY=VALUE
        arg = f"{key}={value}"
        res = await process_runner.run([str(tool), "set", str(file_path), arg], check=True)
        return res.success

    async def add(self, file_path: Path, key: str, value: str) -> bool:
        """Add new key=value in a dictionary file (fails if key already exists)."""
        tool = self._require_tool()
        arg = f"{key}={value}"
        res = await process_runner.run([str(tool), "add", str(file_path), arg], check=True)
        return res.success

    async def remove(self, file_path: Path, key: str) -> bool:
        """Remove key from dictionary file."""
        tool = self._require_tool()
        res = await process_runner.run([str(tool), "remove", str(file_path), key], check=True)
        return res.success

    async def print_all(self, file_path: Path) -> Dict[str, str]:
        """Parse all key-value entries in a dictionary file."""
        tool = self._require_tool()
        res = await process_runner.run([str(tool), "print", str(file_path)], check=True)
        entries: Dict[str, str] = {}
        for line in res.stdout.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                entries[k.strip()] = v.strip().strip('"')
        return entries


# Global singleton instance
dict_tool = DictToolWrapper()
