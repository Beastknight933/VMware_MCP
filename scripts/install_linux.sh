#!/usr/bin/env bash
# ==============================================================================
# Universal VMware Desktop Hypervisor MCP - Linux Installation Script
# ==============================================================================
# Non-elevated installer for Linux hosts (Ubuntu, Debian, Fedora, RHEL, Arch).
# Sets up Python virtual environment, installs VMware MCP, configures systemd
# user service and desktop entry, runs doctor checks, and configures clients.
# ==============================================================================

set -euo pipefail

# 1. Non-Elevated Privilege Check
if [ "${EUID:-$(id -u)}" -eq 0 ]; then
    echo "======================================================================"
    echo " WARNING: Running as root / sudo is not recommended."
    echo " Universal VMware MCP installs as a non-elevated user service."
    echo "======================================================================"
fi

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_ROOT}"

CLIENT="${1:-antigravity}"
HTTP_PORT="${2:-8000}"

echo "======================================================================"
echo " Universal VMware Desktop Hypervisor MCP - Linux Installer"
echo "======================================================================"

# 2. Python Detection
echo -e "\n[1/5] Verifying Python Environment..."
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
    echo "Error: Python 3.10 or higher was not found. Please install python3 (>= 3.10)." >&2
    exit 1
fi

PY_VER="$("$PYTHON_BIN" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')")"
echo "Found supported Python: ${PY_VER} (${PYTHON_BIN})"

# 3. Virtual Environment
echo -e "\n[2/5] Setting up Virtual Environment (.venv)..."
VENV_DIR="${PROJECT_ROOT}/.venv"
if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment at ${VENV_DIR}..."
    "$PYTHON_BIN" -m venv "$VENV_DIR"
else
    echo "Using existing virtual environment at ${VENV_DIR}."
fi

VENV_PY="${VENV_DIR}/bin/python"

# 4. Package Installation
echo -e "\n[3/5] Installing VMware MCP Package and Dependencies..."
"$VENV_PY" -m pip install --upgrade pip setuptools wheel --quiet
"$VENV_PY" -m pip install -e . --quiet
echo "Package installed successfully."

# 5. User Service & Desktop Integration
echo -e "\n[4/5] Installing systemd User Service & Desktop Entry..."
"$VENV_PY" -m vmware_mcp install-service --transport http --port "${HTTP_PORT}" || true

# 6. Pre-flight Health & Diagnostic Check
echo -e "\n[5/5] Running Pre-Flight Diagnostics (Doctor)..."
"$VENV_PY" -m vmware_mcp doctor || true

# 7. Configure Client
echo -e "\nConfiguring MCP Client: ${CLIENT}..."
"$VENV_PY" -m vmware_mcp config-client --client "${CLIENT}" --transport stdio --write || true

echo -e "\n======================================================================"
echo " INSTALLATION COMPLETED SUCCESSFULLY!"
echo "======================================================================"
echo "Run manually in stdio mode:"
echo "  ${VENV_PY} -m vmware_mcp --transport stdio"
echo "Run manually in HTTP mode:"
echo "  ${VENV_PY} -m vmware_mcp --transport http --port ${HTTP_PORT}"
echo "Systemd user service status:"
echo "  systemctl --user status vmware-mcp.service"
echo "======================================================================"
