"""
Unit and Integration Tests for Cross-Platform Distribution and Deployment (Phase 15).
Covers pre-flight diagnostics (doctor), client configuration generator,
service installers (systemd, LaunchAgent, Windows Startup), and CLI routing.
"""

import json
from pathlib import Path
import sys
from unittest.mock import MagicMock, patch

import pytest

from vmware_mcp.client_config import (
    generate_config,
    get_default_config_path,
    write_config_file,
)
from vmware_mcp.doctor import CheckItem, Doctor, DoctorReport
from vmware_mcp.service_installer import ServiceInstaller


class TestDoctorDiagnostics:
    """Tests for pre-flight health checker and diagnostic engine."""

    def test_doctor_report_metrics(self):
        report = DoctorReport(
            os_name="linux",
            os_version="Ubuntu 24.04",
            cpu_architecture="x86_64",
            is_apple_silicon=False,
            hypervisor_name="workstation",
            hypervisor_version="25.0.1",
            checks=[
                CheckItem(name="Python", category="Env", status="PASS", message="OK"),
                CheckItem(name="Venv", category="Env", status="WARN", message="Warning", remediation="Fix it"),
                CheckItem(name="Binary", category="Hypervisor", status="FAIL", message="Missing", remediation="Install it"),
            ]
        )
        assert report.passed_count == 1
        assert report.warn_count == 1
        assert report.fail_count == 1
        assert report.is_healthy is False

        data = report.to_dict()
        assert data["summary"]["healthy"] is False
        assert data["summary"]["passed"] == 1
        assert data["summary"]["failures"] == 1
        assert len(data["checks"]) == 3

        text = report.render_text(use_color=False)
        assert "SYSTEM HAS ISSUES REQUIRING ATTENTION" in text
        assert "Remediation: Fix it" in text

    def test_doctor_checks_windows(self):
        doc = Doctor()
        report = doc.run_all_checks()
        assert isinstance(report, DoctorReport)
        assert report.os_name in ("windows", "linux", "darwin")
        assert len(report.checks) >= 5

    def test_doctor_checks_linux_mocked(self, monkeypatch):
        mock_host = MagicMock()
        mock_host.platform_name = "linux"
        mock_host.cpu_architecture = "x86_64"
        mock_host.is_apple_silicon = False
        mock_host.display_server = "x11"
        mock_host.list_services.return_value = []

        mock_hyp = MagicMock()
        mock_hyp.hypervisor_family = "workstation"
        mock_hyp.get_version_and_build.return_value = ("25.0.1", "25219725", "25H2")
        mock_hyp.resolve_install_directory.return_value = Path("/usr/lib/vmware")
        mock_hyp.get_binary_path.return_value = Path("/usr/bin/vmrun")

        with patch("vmware_mcp.doctor.get_host_adapter", return_value=mock_host), \
             patch("vmware_mcp.doctor.get_hypervisor_adapter", return_value=mock_hyp), \
             patch("shutil.which", return_value="/usr/bin/xdotool"):
            doc = Doctor()
            report = doc.run_all_checks()

            assert report.os_name == "linux"
            x11_check = next((c for c in report.checks if c.name == "X11 Automation (xdotool)"), None)
            assert x11_check is not None
            assert x11_check.status == "PASS"

    def test_doctor_checks_macos_mocked(self, monkeypatch):
        mock_host = MagicMock()
        mock_host.platform_name = "darwin"
        mock_host.cpu_architecture = "arm64"
        mock_host.is_apple_silicon = True
        mock_host.has_accessibility_permission.return_value = True
        mock_host.has_screen_recording_permission.return_value = False
        mock_host.list_services.return_value = []

        mock_hyp = MagicMock()
        mock_hyp.hypervisor_family = "fusion"
        mock_hyp.get_version_and_build.return_value = ("13.5.0", "22583790", "13.x")
        mock_hyp.resolve_install_directory.return_value = Path("/Applications/VMware Fusion.app")
        mock_hyp.get_binary_path.return_value = Path("/Applications/VMware Fusion.app/Contents/Public/vmrun")

        with patch("vmware_mcp.doctor.get_host_adapter", return_value=mock_host), \
             patch("vmware_mcp.doctor.get_hypervisor_adapter", return_value=mock_hyp), \
             patch("shutil.which", return_value="/usr/bin/security"):
            doc = Doctor()
            report = doc.run_all_checks()

            assert report.os_name == "darwin"
            assert report.is_apple_silicon is True

            ax_check = next(c for c in report.checks if c.name == "macOS Accessibility Permission")
            assert ax_check.status == "PASS"

            scr_check = next(c for c in report.checks if c.name == "macOS Screen Recording Permission")
            assert scr_check.status == "WARN"
            assert "System Settings" in scr_check.remediation


class TestClientConfigurationGenerator:
    """Tests for generating client configs for Antigravity, Codex, Claude, Generic."""

    def test_generate_config_stdio(self):
        cfg = generate_config(
            client="antigravity",
            transport="stdio",
            python_path="C:\\Custom\\python.exe",
        )
        assert "mcpServers" in cfg
        assert "vmware" in cfg["mcpServers"]
        server = cfg["mcpServers"]["vmware"]
        assert server["command"] == "C:\\Custom\\python.exe"
        assert server["args"] == ["-m", "vmware_mcp", "--transport", "stdio"]
        assert server["env"]["PYTHONUNBUFFERED"] == "1"

    def test_generate_config_http(self):
        cfg = generate_config(
            client="claude",
            transport="http",
            host="127.0.0.1",
            port=9000,
        )
        assert "mcpServers" in cfg
        server = cfg["mcpServers"]["vmware"]
        assert server["url"] == "http://127.0.0.1:9000/mcp"
        assert server["transport"] == "sse"

    def test_write_and_merge_config_file(self, tmp_path):
        target_file = tmp_path / "antigravity" / "mcp_config.json"
        
        # Initial config with another server
        initial_data = {
            "mcpServers": {
                "existing-server": {
                    "command": "node",
                    "args": ["server.js"]
                }
            }
        }
        target_file.parent.mkdir(parents=True)
        with open(target_file, "w", encoding="utf-8") as f:
            json.dump(initial_data, f)

        new_config = generate_config(client="antigravity", transport="stdio")
        write_config_file(client="antigravity", config_dict=new_config, target_path=target_file, merge=True)

        with open(target_file, "r", encoding="utf-8") as f:
            merged = json.load(f)

        assert "existing-server" in merged["mcpServers"]
        assert "vmware" in merged["mcpServers"]
        assert merged["mcpServers"]["vmware"]["args"] == ["-m", "vmware_mcp", "--transport", "stdio"]

    def test_get_default_config_path(self):
        p_anti = get_default_config_path("antigravity")
        assert p_anti.name == "mcp_config.json"
        assert ".antigravity" in str(p_anti)

        p_codex = get_default_config_path("codex")
        assert p_codex.name == "config.json"
        assert ".codex" in str(p_codex)

        p_claude = get_default_config_path("claude")
        assert p_claude.name == "claude_desktop_config.json"


class TestServiceInstaller:
    """Tests for systemd, LaunchAgent, and Windows startup service integration."""

    def test_linux_service_installation(self, tmp_path, monkeypatch):
        installer = ServiceInstaller(platform_name="linux")
        mock_file = tmp_path / ".config" / "systemd" / "user" / "vmware-mcp.service"
        mock_desktop = tmp_path / ".local" / "share" / "applications" / "vmware-mcp.desktop"

        monkeypatch.setattr(installer, "get_service_file_path", lambda: mock_file)
        monkeypatch.setattr(installer, "get_desktop_entry_path", lambda: mock_desktop)

        path = installer.install(transport="http", port=8000, enable_and_start=False)
        assert path == mock_file
        assert mock_file.is_file()
        assert mock_desktop.is_file()

        content = mock_file.read_text(encoding="utf-8")
        assert "ExecStart=" in content
        assert "--transport http" in content
        assert "--port 8000" in content

        # Test uninstall
        installer.uninstall()
        assert not mock_file.exists()
        assert not mock_desktop.exists()

    def test_macos_launchagent_installation(self, tmp_path, monkeypatch):
        installer = ServiceInstaller(platform_name="darwin")
        mock_file = tmp_path / "Library" / "LaunchAgents" / "com.vmware.mcp.plist"

        monkeypatch.setattr(installer, "get_service_file_path", lambda: mock_file)

        path = installer.install(transport="http", port=8000, enable_and_start=False)
        assert path == mock_file
        assert mock_file.is_file()

        content = mock_file.read_text(encoding="utf-8")
        assert "<string>com.vmware.mcp</string>" in content
        assert "<string>--transport</string>" in content

        installer.uninstall()
        assert not mock_file.exists()

    def test_windows_startup_installation(self, tmp_path, monkeypatch):
        installer = ServiceInstaller(platform_name="windows")
        mock_file = tmp_path / "Startup" / "vmware-mcp.bat"

        monkeypatch.setattr(installer, "get_service_file_path", lambda: mock_file)

        path = installer.install(transport="http", port=8000, enable_and_start=False)
        assert path == mock_file
        assert mock_file.is_file()

        content = mock_file.read_text(encoding="utf-8")
        assert "vmware_mcp" in content
        assert "--transport http" in content

        installer.uninstall()
        assert not mock_file.exists()


class TestCliSubcommands:
    """Tests for CLI subcommands in __main__.py."""

    def test_cli_doctor_routing(self, monkeypatch):
        from vmware_mcp.__main__ import _run_doctor
        with patch("vmware_mcp.doctor.run_doctor", return_value=0) as mock_doc:
            with pytest.raises(SystemExit) as exc:
                _run_doctor(["--json"])
            assert exc.value.code == 0
            mock_doc.assert_called_once_with(output_json=True, use_color=True)

    def test_cli_config_client_routing(self, capsys):
        from vmware_mcp.__main__ import _run_config_client
        with pytest.raises(SystemExit) as exc:
            _run_config_client(["--client", "antigravity", "--transport", "stdio"])
        assert exc.value.code == 0
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "mcpServers" in data
        assert "vmware" in data["mcpServers"]
