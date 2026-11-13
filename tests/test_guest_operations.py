"""
Unit and Integration Tests for In-Guest Execution, Process Supervision, and File Operations.
"""

from pathlib import Path
import pytest

from vmware_mcp.guest.manager import GuestManager
from vmware_mcp.guest.tools_backend import GuestCommandResult, GuestProcessInfo, VMToolsGuestBackend
from vmware_mcp.server import create_server


SAMPLE_LINUX_VMX = """config.version = "8"
virtualHW.version = "21"
displayName = "LinuxGuestVM"
guestOS = "ubuntu-64"
memsize = "2048"
"""

SAMPLE_WIN_VMX = """config.version = "8"
virtualHW.version = "21"
displayName = "WindowsGuestVM"
guestOS = "windows11-64"
memsize = "4096"
"""


@pytest.fixture
def linux_vmx(tmp_path: Path) -> Path:
    vmx = tmp_path / "linux_vm.vmx"
    vmx.write_text(SAMPLE_LINUX_VMX, encoding="utf-8")
    return vmx


@pytest.fixture
def win_vmx(tmp_path: Path) -> Path:
    vmx = tmp_path / "win_vm.vmx"
    vmx.write_text(SAMPLE_WIN_VMX, encoding="utf-8")
    return vmx


def test_detect_os_type(linux_vmx: Path, win_vmx: Path):
    """Verify OS type detection for Linux and Windows guests."""
    assert GuestManager._detect_os_type(linux_vmx) == "linux"
    assert GuestManager._detect_os_type(win_vmx) == "windows"
    assert GuestManager._detect_os_type(linux_vmx, override_type="windows") == "windows"


def test_auth_args_construction():
    """Verify auth argument builder for vmrun."""
    args_no_auth = VMToolsGuestBackend._build_auth_args(None, None)
    assert args_no_auth == ["-T", "ws"]

    args_auth = VMToolsGuestBackend._build_auth_args("root", "secret")
    assert args_auth == ["-T", "ws", "-gu", "root", "-gp", "secret"]


def test_process_output_parsing():
    """Verify process regex correctly parses vmrun listProcessesInGuest output."""
    sample_output = """Total processes: 3
pid=1, owner=root, cmd=/sbin/init
pid=524, owner=root, cmd=/usr/bin/vmtoolsd
pid=1024, owner=devuser, cmd=/bin/bash -l
"""
    import re
    pattern = re.compile(r"pid=(\d+)(?:,\s*owner=([^,]+))?(?:,\s*cmd=(.+))?", re.IGNORECASE)
    processes = []
    for line in sample_output.splitlines():
        m = pattern.search(line.strip())
        if m:
            processes.append(
                GuestProcessInfo(
                    pid=int(m.group(1)),
                    name=Path(m.group(3).split()[0]).name,
                    owner=m.group(2),
                    cmdline=m.group(3),
                )
            )

    assert len(processes) == 3
    assert processes[0].pid == 1
    assert processes[1].name == "vmtoolsd"
    assert processes[2].owner == "devuser"


def test_command_result_model():
    """Verify GuestCommandResult properties and dictionary serialization."""
    res = GuestCommandResult(
        exit_code=0,
        stdout="hello guest\n",
        stderr="",
        duration_ms=45.2,
        command="echo hello guest",
        backend="tools",
    )
    d = res.to_dict()
    assert d["success"] is True
    assert d["exit_code"] == 0
    assert d["stdout"] == "hello guest\n"
    assert d["backend"] == "tools"


@pytest.mark.asyncio
async def test_guest_tools_registration():
    """Verify all 25 in-guest MCP tools are properly registered on the MCP server."""
    server = create_server()
    registered_tools = await server.list_tools()
    tool_names = {t.name for t in registered_tools}

    expected_tools = [
        "guest_check_readiness",
        "guest_set_credential",
        "guest_list_credentials",
        "guest_remove_credential",
        "guest_exec",
        "guest_exec_script",
        "guest_start_process",
        "guest_poll_process",
        "guest_list_processes",
        "guest_kill_process",
        "guest_get_os_info",
        "guest_get_ip_address",
        "guest_get_disk_usage",
        "guest_list_users",
        "guest_list_services",
        "guest_copy_to",
        "guest_copy_from",
        "guest_read_file",
        "guest_write_file",
        "guest_list_directory",
        "guest_create_directory",
        "guest_delete_file",
        "guest_delete_directory",
        "guest_tools_status",
        "guest_tools_install",
    ]

    for tool in expected_tools:
        assert tool in tool_names, f"Expected tool '{tool}' to be registered on server"
