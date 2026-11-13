"""
Clipboard Interaction Controller for Windows Host and VMware Workstation Guests.
Coordinates shared clipboard buffers when VMware Tools guest isolation copy/paste is enabled.
"""

from typing import Any, Dict, Optional

try:
    import win32clipboard
    import win32con
    HAS_WIN32_CLIPBOARD = True
except ImportError:
    win32clipboard = None
    win32con = None
    HAS_WIN32_CLIPBOARD = False

from vmware_mcp.logging import logger
from vmware_mcp.exceptions import VMwareUnsupportedCapabilityError


class ClipboardController:
    """Manages clipboard text inspection and injection for host-guest synchronization."""

    @classmethod
    def get_clipboard_text(cls) -> Dict[str, Any]:
        """Read the current text content from the clipboard."""
        if not HAS_WIN32_CLIPBOARD:
            return {"content": "", "length": 0, "has_text": False, "error": "Clipboard API unavailable in this environment."}
        try:
            win32clipboard.OpenClipboard()
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            elif win32clipboard.IsClipboardFormatAvailable(win32con.CF_TEXT):
                data = win32clipboard.GetClipboardData(win32con.CF_TEXT).decode("utf-8", errors="replace")
            else:
                data = ""
            return {"content": data, "length": len(data), "has_text": bool(data)}
        except Exception as e:
            logger.warning(f"Could not read clipboard: {e}")
            return {"content": "", "length": 0, "has_text": False, "error": str(e)}
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass

    @classmethod
    def get_text(cls) -> Optional[str]:
        """Convenience method returning plain string content or None."""
        res = cls.get_clipboard_text()
        return res.get("content") if res.get("has_text") else None

    @classmethod
    def set_clipboard_text(cls, text: str) -> Dict[str, Any]:
        """Place text on the clipboard for pasting into the virtual machine."""
        if not HAS_WIN32_CLIPBOARD:
            raise VMwareUnsupportedCapabilityError(
                capability="clipboard_write",
                deployment_mode="docker",
                remediation="Win32 clipboard access requires Windows Host Bridge running on the host desktop.",
            )
        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
            return {"bytes_set": len(text.encode("utf-8")), "success": True}
        except Exception as e:
            logger.warning(f"Could not write to clipboard: {e}")
            return {"bytes_set": 0, "success": False, "error": str(e)}
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass

    @classmethod
    def set_text(cls, text: str) -> bool:
        """Convenience method returning boolean success."""
        res = cls.set_clipboard_text(text)
        return bool(res.get("success", False))
