"""
Windows Session Identification and Session 0 Isolation Detection for VMware MCP.
"""

import ctypes
import os


def get_current_session_id() -> int:
    """
    Retrieve the Windows Terminal Services session ID for the current process.
    Session 0 = Isolated non-interactive service session.
    Session 1+ = Interactive desktop user session.
    Returns -1 if not running on Windows or if detection fails.
    """
    if not hasattr(ctypes, "windll"):
        return -1
    try:
        sid = ctypes.c_ulong()
        if ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid)):
            return int(sid.value)
    except Exception:
        pass
    return -1
