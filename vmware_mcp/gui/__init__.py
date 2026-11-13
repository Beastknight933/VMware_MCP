"""
VMware GUI, Display, and Interactive Automation Subsystems.
"""

from vmware_mcp.gui.clipboard import ClipboardController
from vmware_mcp.gui.display import DisplayController
from vmware_mcp.gui.input import InputInjector
from vmware_mcp.gui.models import DisplayStateInfo, MouseButton, ScreenshotResult, WindowInfo
from vmware_mcp.gui.screenshot import ScreenshotEngine
from vmware_mcp.gui.window import VMWindowController

__all__ = [
    "ClipboardController",
    "DisplayController",
    "InputInjector",
    "DisplayStateInfo",
    "MouseButton",
    "ScreenshotResult",
    "WindowInfo",
    "ScreenshotEngine",
    "VMWindowController",
]
