"""
Clipboard Interaction Controller for Windows Host and VMware Workstation Guests.
Coordinates shared clipboard buffers when VMware Tools guest isolation copy/paste is enabled.
"""

from typing import Any, Dict, Optional
import win32clipboard
import win32con

from vmware_mcp.logging import logger


class ClipboardController:
    """Manages clipboard text inspection and injection for host-guest synchronization."""

    @classmethod
    def get_clipboard_text(cls) -> Dict[str, Any]:
        """Read the current text content from the clipboard."""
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
    def set_clipboard_text(cls, text: str) -> Dict[str, Any]:
        """Place text on the clipboard for pasting into the virtual machine."""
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
