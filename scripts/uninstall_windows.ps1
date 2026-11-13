<#
.SYNOPSIS
    Universal VMware Desktop Hypervisor MCP - Windows Uninstallation Script.
.DESCRIPTION
    Non-elevated uninstaller for Windows hosts.
    Removes user startup scripts, terminates running bridge/server processes,
    and optionally removes virtual environment and log files.
#>

[CmdletBinding()]
param (
    [switch]$RemoveVenv,
    [switch]$KeepLogs
)

$ErrorActionPreference = "Continue"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Universal VMware Desktop Hypervisor MCP - Windows Uninstaller " -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Terminate running processes
Write-Host "`n[1/3] Terminating running MCP and Host Bridge processes..." -ForegroundColor Cyan
Get-Process -Name "vmware_host_bridge", "vmware-host-bridge" -ErrorAction SilentlyContinue | Stop-Process -Force
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*vmware_mcp*" } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
}

# 2. Remove Startup Launcher
Write-Host "`n[2/3] Removing User Startup launchers..." -ForegroundColor Cyan
$startupFolder = [Environment]::GetFolderPath("Startup")
$bridgeBat = Join-Path $startupFolder "VMware_Host_Bridge.bat"
$serverBat = Join-Path $startupFolder "vmware-mcp.bat"

if (Test-Path $bridgeBat) {
    Remove-Item $bridgeBat -Force
    Write-Host "Removed: $bridgeBat" -ForegroundColor Green
}
if (Test-Path $serverBat) {
    Remove-Item $serverBat -Force
    Write-Host "Removed: $serverBat" -ForegroundColor Green
}

# 3. Clean up Venv and Logs
$projectRoot = Split-Path -Parent $PSScriptRoot
if ($RemoveVenv) {
    Write-Host "`n[3/3] Removing virtual environment..." -ForegroundColor Cyan
    $venvPath = Join-Path $projectRoot ".venv"
    if (Test-Path $venvPath) {
        Remove-Item -Recurse -Force $venvPath
        Write-Host "Removed: $venvPath" -ForegroundColor Green
    }
}

if (-not $KeepLogs) {
    $logDir = Join-Path $projectRoot "logs"
    if (Test-Path $logDir) {
        Remove-Item -Recurse -Force $logDir -ErrorAction SilentlyContinue
    }
}

Write-Host "`n============================================================" -ForegroundColor Green
Write-Host " UNINSTALLATION COMPLETED." -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
