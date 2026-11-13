<#
.SYNOPSIS
    Universal VMware Desktop Hypervisor MCP - Windows Installation Script.
.DESCRIPTION
    Non-elevated installer for Windows 10/11 x64 hosts.
    Sets up Python virtual environment, installs VMware MCP, configures
    user startup for the Windows Host Bridge, runs pre-flight diagnostics,
    and configures AI MCP clients.
#>

[CmdletBinding()]
param (
    [string]$Client = "antigravity",
    [switch]$SkipVenv,
    [switch]$SkipBridgeAutostart,
    [switch]$SkipClientConfig,
    [int]$HttpPort = 8000
)

$ErrorActionPreference = "Stop"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Universal VMware Desktop Hypervisor MCP - Windows Installer " -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Non-Elevated Privilege Verification
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) {
    Write-Host "[INFO] Running with Administrator privileges. (Standard user also supported)." -ForegroundColor Yellow
} else {
    Write-Host "[INFO] Running as standard user. No elevation required." -ForegroundColor Green
}

# 2. Python Detection
Write-Host "`n[1/5] Verifying Python Environment..." -ForegroundColor Cyan
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    $pythonCmd = Get-Command py -ErrorAction SilentlyContinue
}

if (-not $pythonCmd) {
    Write-Error "Python was not found in PATH. Please install Python 3.10+ 64-bit from python.org."
    exit 1
}

$pyVersion = & $pythonCmd.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"
$isSupported = & $pythonCmd.Source -c "import sys; print(sys.version_info >= (3, 10))"

if ($isSupported -ne "True") {
    Write-Error "Python version $pyVersion is unsupported. Requires Python 3.10 or higher."
    exit 1
}
Write-Host "Found Python $pyVersion ($($pythonCmd.Source))" -ForegroundColor Green

# 3. Virtual Environment Setup
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

if (-not $SkipVenv) {
    Write-Host "`n[2/5] Configuring Python Virtual Environment (.venv)..." -ForegroundColor Cyan
    $venvPath = Join-Path $projectRoot ".venv"
    if (-not (Test-Path $venvPath)) {
        Write-Host "Creating virtual environment at $venvPath..."
        & $pythonCmd.Source -m venv $venvPath
    } else {
        Write-Host "Using existing virtual environment at $venvPath."
    }
    $targetPy = Join-Path $venvPath "Scripts\python.exe"
} else {
    $targetPy = $pythonCmd.Source
}

Write-Host "`n[3/5] Installing VMware MCP Package and Dependencies..." -ForegroundColor Cyan
& $targetPy -m pip install --upgrade pip setuptools wheel --quiet
& $targetPy -m pip install -e . --quiet
Write-Host "Package installed successfully." -ForegroundColor Green

# 4. Windows Host Bridge Startup Integration
if (-not $SkipBridgeAutostart) {
    Write-Host "`n[4/5] Configuring Windows Host Bridge User Startup..." -ForegroundColor Cyan
    $startupFolder = [Environment]::GetFolderPath("Startup")
    $launcherPath = Join-Path $startupFolder "VMware_Host_Bridge.bat"
    
    $bridgeScript = "@echo off`r`nrem Universal VMware Host Bridge Auto-Start`r`nstart `"VMware Host Bridge`" /min `"$targetPy`" -m vmware_mcp.bridge.daemon`r`n"
    Set-Content -Path $launcherPath -Value $bridgeScript -Encoding Ascii
    Write-Host "Host Bridge user startup launcher created at: $launcherPath" -ForegroundColor Green
    Write-Host "(Host Bridge will launch automatically on login in user interactive desktop session)." -ForegroundColor Gray
}

# 5. Pre-flight Health & Diagnostic Check
Write-Host "`n[5/5] Running Pre-Flight Diagnostics (Doctor)..." -ForegroundColor Cyan
& $targetPy -m vmware_mcp doctor

# 6. Automatic Client Configuration
if (-not $SkipClientConfig) {
    Write-Host "`nConfiguring MCP Client: $Client..." -ForegroundColor Cyan
    try {
        & $targetPy -m vmware_mcp config-client --client $Client --transport stdio --write
        Write-Host "Client configuration written for $Client." -ForegroundColor Green
    } catch {
        Write-Host "Warning: Could not automatically write client config: $_" -ForegroundColor Yellow
        Write-Host "Run manually: $targetPy -m vmware_mcp config-client --client $Client" -ForegroundColor Gray
    }
}

Write-Host "`n============================================================" -ForegroundColor Green
Write-Host " INSTALLATION COMPLETED SUCCESSFULLY!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host "To start the MCP server manually:"
Write-Host "  $targetPy -m vmware_mcp --transport stdio" -ForegroundColor Cyan
Write-Host "Or via HTTP on port $HttpPort:"
Write-Host "  $targetPy -m vmware_mcp --transport http --port $HttpPort" -ForegroundColor Cyan
Write-Host "`nTo start the Host Bridge manually in current session:"
Write-Host "  $targetPy -m vmware_mcp.bridge.daemon" -ForegroundColor Cyan
