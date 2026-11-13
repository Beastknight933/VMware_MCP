"""
Pytest Fixtures and Test Configuration for VMware MCP Tests.
"""

import os
from pathlib import Path
import tempfile
import pytest

from vmware_mcp.config import VMwareMCPConfig, get_config, reset_config
from vmware_mcp.server import create_server


@pytest.fixture(autouse=True)
def clean_config():
    """Ensure a clean configuration state for each test."""
    temp_dir = Path(tempfile.mkdtemp(prefix="vmware_mcp_test_"))
    audit_file = temp_dir / "audit.jsonl"

    test_config = VMwareMCPConfig(
        log_level="DEBUG",
        audit_log_path=audit_file,
        default_timeout_sec=5.0,
    )
    reset_config(test_config)
    yield test_config
    reset_config()


@pytest.fixture
def mcp_server():
    """Fixture providing a freshly instantiated MCP server."""
    return create_server()
