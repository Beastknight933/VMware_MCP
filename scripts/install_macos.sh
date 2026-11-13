#!/usr/bin/env bash
# ==============================================================================
# Universal VMware Desktop Hypervisor MCP - macOS Installation Script
# ==============================================================================
# Non-elevated installer for macOS hosts (Apple Silicon ARM64 & Intel x86_64).
# Sets up Python virtual environment, installs VMware MCP, configures LaunchAgent
# user service, verifies Fusion installation, displays TCC privacy guidance,
# and configures AI MCP clients.
# ==============================================================================

set -euo pipefail

# 1. Non-Elevated Privilege Check
if [ "${EUID:-$(id -u)}" -eq 0 ]; then
    echo "======================================================================"
    echo " WARNING: Running as root is not recommended."
    echo " Universal VMware MCP installs as a non-elevated user LaunchAgent."
    echo "======================================================================"
fi

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_ROOT}"

CLIENT="${1:-antigravity}"
HTTP_PORT="${2:-8000}"

echo "======================================================================"
echo " Universal VMware Desktop Hypervisor MCP - macOS Installer"
echo "======================================================================"

# 2. Hardware Architecture & Fusion Verification
ARCH="$(uname -m)"
echo -e "\n[1/6] Verifying Hardware Architecture and VMware Fusion..."
echo "Host Architecture: ${ARCH}"
if [ "$ARCH" = "arm64" ]; then
    echo "Hardware: Apple Silicon (ARM64) detected."
    echo "Note: Apple Silicon virtualizes ARM64 guests. x86 guests are not supported."
fi

FUSION_PATH="/Applications/VMware Fusion.app"
if [ -d "$FUSION_PATH" ]; then
    echo "Found VMware Fusion: ${FUSION_PATH}"
else
    echo "Warning: VMware Fusion not found at ${FUSION_PATH}."
    echo "Please install VMware Fusion from https://www.vmware.com/products/fusion.html"
fi

# 3. Python Detection
echo -e "\n[2/6] Verifying Python Environment..."
PYTHON_BIN=""
for cmd in python3 python; do
    if command -v "$cmd" >/dev/null 2>&1; then
        if "$cmd" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>/dev/null; then
            PYTHON_BIN="$(command -v "$cmd")"
            break
        fi
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    echo "Error: Python 3.10+ was not found. Please install Python 3.10+ via brew or python.org:" >&2
    echo "  brew install python@3.12" >&2
    exit 1
fi

PY_VER="$("$PYTHON_BIN" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')")"
echo "Found supported Python: ${PY_VER} (${PYTHON_BIN})"

# 4. Virtual Environment
echo -e "\n[3/6] Configuring Virtual Environment (.venv)..."
VENV_DIR="${PROJECT_ROOT}/.venv"
if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment at ${VENV_DIR}..."
    "$PYTHON_BIN" -m venv "$VENV_DIR"
else
    echo "Using existing virtual environment at ${VENV_DIR}."
fi

VENV_PY="${VENV_DIR}/bin/python"

# 5. Package Installation
echo -e "\n[4/6] Installing VMware MCP Package and Dependencies..."
"$VENV_PY" -m pip install --upgrade pip setuptools wheel --quiet
"$VENV_PY" -m pip install -e . --quiet
echo "Package installed successfully."

# 6. LaunchAgent Integration
echo -e "\n[5/6] Configuring macOS LaunchAgent User Service..."
"$VENV_PY" -m vmware_mcp install-service --transport http --port "${HTTP_PORT}" || true

# 7. Privacy Permissions Guidance (TCC)
echo -e "\n[6/6] macOS Privacy & Security Permissions Guidance (TCC):"
echo "----------------------------------------------------------------------"
echo "To enable full GUI automation (screenshots, window focus, keystrokes):"
echo "1. Open System Settings > Privacy & Security > Accessibility"
echo "   -> Add and enable your Terminal / IDE application."
echo "2. Open System Settings > Privacy & Security > Screen Recording"
echo "   -> Add and enable your Terminal / IDE application."
echo "3. Optional: Install 'cliclick' for mouse click automation:"
echo "   -> brew install cliclick"
echo "----------------------------------------------------------------------"

# 8. Pre-flight Health & Diagnostic Check
echo -e "\nRunning Pre-Flight Diagnostics (Doctor)..."
"$VENV_PY" -m vmware_mcp doctor || true

# 9. Configure Client
echo -e "\nConfiguring MCP Client: ${CLIENT}..."
"$VENV_PY" -m vmware_mcp config-client --client "${CLIENT}" --transport stdio --write || true

echo -e "\n======================================================================"
echo " INSTALLATION COMPLETED SUCCESSFULLY!"
echo "======================================================================"
echo "Run manually in stdio mode:"
echo "  ${VENV_PY} -m vmware_mcp --transport stdio"
echo "Run manually in HTTP mode:"
echo "  ${VENV_PY} -m vmware_mcp --transport http --port ${HTTP_PORT}"
echo "LaunchAgent logs are stored at:"
echo "  ~/Library/Logs/vmware_mcp.stdout.log"
echo "  ~/Library/Logs/vmware_mcp.stderr.log"
echo "======================================================================"
