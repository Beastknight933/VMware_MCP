"""
Unit Tests for Centralized Configuration (vmware_mcp.config).
"""

import os
from pathlib import Path
import pytest

from vmware_mcp.config import VMwareMCPConfig, get_config, reset_config


def test_default_config_values():
    """Verify default configuration attributes."""
    cfg = VMwareMCPConfig()
    assert cfg.server_name == "universal-vmware-mcp"
    assert cfg.server_version == "0.1.0"
    assert cfg.default_timeout_sec == 30.0
    assert cfg.transport == "stdio"
    assert cfg.http_port == 8000
    assert isinstance(cfg.allowed_roots, list)
    assert len(cfg.allowed_roots) > 0


def test_env_var_overrides(monkeypatch):
    """Verify that environment variables properly override defaults."""
    monkeypatch.setenv("VMWARE_MCP_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("VMWARE_MCP_DEFAULT_TIMEOUT_SEC", "45.5")
    monkeypatch.setenv("VMWARE_MCP_TRANSPORT", "http")
    monkeypatch.setenv("VMWARE_MCP_HTTP_PORT", "9090")

    cfg = VMwareMCPConfig()
    assert cfg.log_level == "DEBUG"
    assert cfg.default_timeout_sec == 45.5
    assert cfg.transport == "http"
    assert cfg.http_port == 9090


def test_singleton_management():
    """Verify get_config and reset_config singleton behavior."""
    cfg1 = get_config()
    cfg2 = get_config()
    assert cfg1 is cfg2

    custom_cfg = VMwareMCPConfig(log_level="CRITICAL")
    reset_config(custom_cfg)
    assert get_config().log_level == "CRITICAL"
