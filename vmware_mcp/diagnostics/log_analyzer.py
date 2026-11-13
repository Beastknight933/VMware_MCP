"""
VMware Log File Parser and Failure Pattern Diagnostic Engine (vmware.log).
"""

from pathlib import Path
import re
from typing import List, Optional

from vmware_mcp.diagnostics.models import LogAnalysisReport, LogFinding
from vmware_mcp.logging import logger


class VMwareLogAnalyzer:
    """Analyzes vmware.log transcripts to identify hypervisor panics, WHP conflicts, and storage locks."""

    # VMware log line regex:
    # 2026-10-25T17:37:02.702Z -INFO vmware-vmx.exe 154136 [ws@4413 threadName="vmx"] ...
    LOG_PATTERN = re.compile(
        r"^(\d{4}-\d{2}-\d{2}T[0-9:.]+Z)\s*-([A-Z]+)\s*([^\s]+)\s*(?:\d+)?\s*\[([^\]]+)\]\s*(.*)$"
    )

    @classmethod
    def analyze_log(cls, log_path: Path, max_lines: int = 3000) -> LogAnalysisReport:
        """Parse and diagnose errors in a vmware.log file."""
        norm_path = log_path.resolve()
        if not norm_path.is_file():
            return LogAnalysisReport(
                log_path=str(norm_path),
                total_lines=0,
                error_count=0,
                warning_count=0,
                findings=[],
                recommendations=["Log file does not exist on disk."],
            )

        try:
            raw_lines = norm_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception as e:
            return LogAnalysisReport(
                log_path=str(norm_path),
                total_lines=0,
                error_count=1,
                warning_count=0,
                findings=[LogFinding(level="ERROR", source="reader", message=f"Could not read log file: {e}", category="SYSTEM")],
                recommendations=["Check read permissions on VM directory."],
            )

        total_lines = len(raw_lines)
        scan_lines = raw_lines[-max_lines:] if total_lines > max_lines else raw_lines

        findings: List[LogFinding] = []
        errors = 0
        warnings = 0
        whp_detected = False
        recs: List[str] = []

        for line in scan_lines:
            s_line = line.strip()
            if not s_line:
                continue

            # Check WHP detection
            if "hyper-v detected" in s_line.lower() or "whp" in s_line.lower():
                whp_detected = True

            match = cls.LOG_PATTERN.match(s_line)
            if match:
                ts, level, proc, thread, msg = match.groups()
                lvl_upper = level.upper()

                if lvl_upper in ("PANIC", "ERROR"):
                    errors += 1
                    cat, rec = cls._classify_error(msg)
                    findings.append(
                        LogFinding(
                            timestamp=ts,
                            level=lvl_upper,
                            source=f"{proc} [{thread}]",
                            message=msg,
                            category=cat,
                            recommendation=rec,
                        )
                    )
                elif lvl_upper == "WARNING":
                    if not any(ign in msg.lower() for ign in ("lock check", "mixer", "set_auto_connect", "scoreboard")):
                        warnings += 1
                        cat, rec = cls._classify_warning(msg)
                        findings.append(
                            LogFinding(
                                timestamp=ts,
                                level="WARNING",
                                source=f"{proc} [{thread}]",
                                message=msg,
                                category=cat,
                                recommendation=rec,
                            )
                        )
                continue

            # Check classic format: 2026-11-13T10:00:10.012Z -vmx| E001: msg
            classic_match = re.match(
                r"^(\d{4}-\d{2}-\d{2}T[0-9:.]+Z)\s*-(?:[a-zA-Z0-9_.-]+)\|\s*([EWIP]\d{3}|[A-Z]+):\s*(.*)$",
                s_line,
            )
            if classic_match:
                ts, code, msg = classic_match.groups()
                code_upper = code.upper()
                if code_upper.startswith("E") or code_upper in ("PANIC", "ERROR"):
                    errors += 1
                    cat, rec = cls._classify_error(msg)
                    findings.append(
                        LogFinding(
                            timestamp=ts,
                            level="ERROR",
                            source="vmx",
                            message=msg,
                            category=cat,
                            recommendation=rec,
                        )
                    )
                elif code_upper.startswith("W") or code_upper == "WARNING":
                    warnings += 1
                    cat, rec = cls._classify_warning(msg)
                    findings.append(
                        LogFinding(
                            timestamp=ts,
                            level="WARNING",
                            source="vmx",
                            message=msg,
                            category=cat,
                            recommendation=rec,
                        )
                    )
                continue

            # Raw fallback check for critical panics
            if "panic:" in s_line.lower() or "error:" in s_line.lower() or "failed" in s_line.lower():
                findings.append(
                    LogFinding(
                        level="ERROR",
                        source="vmx",
                        message=s_line,
                        category="HYPERVISOR",
                        recommendation="Inspect hypervisor panic details.",
                    )
                )
                errors += 1
            elif "warning:" in s_line.lower():
                findings.append(
                    LogFinding(
                        level="WARNING",
                        source="vmx",
                        message=s_line,
                        category="SYSTEM",
                        recommendation="Review warning details.",
                    )
                )
                warnings += 1

        if whp_detected:
            recs.append("VMware Workstation is running in Windows Hypervisor Platform (WHP) coexistence mode alongside Hyper-V.")

        if errors > 0:
            recs.append(f"Found {errors} errors in recent execution log. Review findings for remediation.")

        return LogAnalysisReport(
            log_path=str(norm_path),
            total_lines=total_lines,
            error_count=errors,
            warning_count=warnings,
            whp_detected=whp_detected,
            findings=findings[:50],  # Keep top 50 significant events
            recommendations=recs,
        )

    @staticmethod
    def _classify_error(msg: str) -> tuple[str, str]:
        """Categorize error message and generate actionable recommendation."""
        m_low = msg.lower()
        if "lock" in m_low or "failed to lock" in m_low:
            return "STORAGE", "A virtual disk or configuration file is locked by another process. Check for stale .lck directories."
        if "vmm" in m_low or "virtual machine monitor" in m_low:
            return "HYPERVISOR", "VMM monitor failed to start. Ensure Intel VT-x/AMD-V virtualization is enabled in host BIOS."
        if "whp" in m_low or "hyper-v" in m_low:
            return "HYPERVISOR", "Windows Hypervisor Platform error. Ensure 'Windows Hypervisor Platform' feature is enabled in Windows Features."
        if "cannot open disk" in m_low or "vmdk" in m_low:
            return "STORAGE", "Virtual disk descriptor missing or extent slice corrupt. Verify disk chain integrity."
        if "network" in m_low or "vnet" in m_low:
            return "NETWORK", "Virtual network adapter initialization failure. Verify VMnetDHCP and VMware NAT Service."
        return "SYSTEM", "General virtual machine error. Check host system resources and VMware logs."

    @staticmethod
    def _classify_warning(msg: str) -> tuple[str, str]:
        """Categorize warning message."""
        m_low = msg.lower()
        if "mks" in m_low:
            return "GRAPHICS", "Display rendering warning. Check 3D graphics hardware acceleration settings."
        if "usb" in m_low:
            return "SYSTEM", "USB controller warning. Verify VMware USB Arbitration Service."
        return "SYSTEM", "Non-fatal hypervisor warning."
