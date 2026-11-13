#!/usr/bin/env bash
# ==============================================================================
# Universal VMware Desktop Hypervisor MCP - Linux Uninstallation Script
# ==============================================================================

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_ROOT}"

echo "======================================================================"
echo " Universal VMware Desktop Hypervisor MCP - Linux Uninstaller"
echo "======================================================================"

# 1. Stop and remove systemd user service
echo -e "\n[1/3] Removing systemd user service and desktop entries..."
if [ -f ".venv/bin/python" ]; then
    .venv/bin/python -m vmware_mcp uninstall-service || true
fi

# Fallback manual removal
systemctl --user stop vmware-mcp.service 2>/dev/null || true
systemctl --user disable vmware-mcp.service 2>/dev/null || true
rm -f "${HOME}/.config/systemd/user/vmware-mcp.service" 2>/dev/null || true
rm -f "${HOME}/.local/share/applications/vmware-mcp.desktop" 2>/dev/null || true
systemctl --user daemon-reload 2>/dev/null || true

# 2. Terminate any running processes
echo -e "\n[2/3] Terminating any remaining VMware MCP processes..."
pkill -f "vmware_mcp" 2>/dev/null || true

# 3. Clean up venv if requested
if [ "${1:-}" = "--remove-venv" ]; then
    echo -e "\n[3/3] Removing virtual environment..."
    rm -rf "${PROJECT_ROOT}/.venv"
fi

echo -e "\n======================================================================"
echo " UNINSTALLATION COMPLETED."
echo "======================================================================"
