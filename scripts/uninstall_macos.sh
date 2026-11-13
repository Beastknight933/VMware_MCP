#!/usr/bin/env bash
# ==============================================================================
# Universal VMware Desktop Hypervisor MCP - macOS Uninstallation Script
# ==============================================================================

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_ROOT}"

echo "======================================================================"
echo " Universal VMware Desktop Hypervisor MCP - macOS Uninstaller"
echo "======================================================================"

# 1. Unload and remove LaunchAgent
echo -e "\n[1/3] Removing LaunchAgent..."
PLIST_PATH="${HOME}/Library/LaunchAgents/com.vmware.mcp.plist"
if [ -f "$PLIST_PATH" ]; then
    launchctl unload "$PLIST_PATH" 2>/dev/null || true
    rm -f "$PLIST_PATH"
    echo "Removed LaunchAgent: ${PLIST_PATH}"
fi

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
