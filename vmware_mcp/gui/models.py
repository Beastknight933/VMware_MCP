"""
Pydantic Data Models for VMware GUI, Display, and Input Automation.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class MouseButton(str, Enum):
    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"


class WindowInfo(BaseModel):
    """Information regarding a detected VMware Workstation window."""

    hwnd: int = Field(description="Win32 window handle")
    title: str = Field(description="Window title text")
    class_name: str = Field(description="Win32 window class name")
    pid: int = Field(description="Process ID owning the window")
    is_visible: bool = Field(description="Whether the window is visible")
    is_foreground: bool = Field(description="Whether window is currently active in foreground")
    rect: Dict[str, int] = Field(description="Window bounding rectangle (left, top, right, bottom)")
    client_rect: Dict[str, int] = Field(description="Window client viewport rectangle (width, height)")


class VMDisplaySurfaceInfo(BaseModel):
    """Detailed geometry and handles for the guest display surface."""

    vmx_path: str = Field(description="Target .vmx file path")
    display_name: str = Field(description="Resolved display name")
    main_window_hwnd: int = Field(description="Main application window handle (VMUIFrame)")
    main_window_title: str = Field(description="Main window title")
    viewport_hwnd: int = Field(description="Embedded MKS display surface handle (MKSEmbedded/ViewPort)")
    viewport_class: str = Field(description="Window class of the viewport")
    viewport_rect: Dict[str, int] = Field(description="Client rectangle of the guest display surface (width, height)")
    screen_rect: Dict[str, int] = Field(description="Screen coordinate bounds of the guest display surface (left, top, right, bottom)")
    is_minimized: bool = Field(default=False, description="Whether the main window is minimized")
    is_foreground: bool = Field(default=False, description="Whether the window currently holds desktop focus")
    tab_name: Optional[str] = Field(default=None, description="Active or matched tab name if multi-tab window")


class DisplayStateInfo(BaseModel):
    """Current display, windowing, and frame buffer state of a virtual machine."""

    vmx_path: str = Field(description="Path to target .vmx file")
    display_name: str = Field(description="VM display name")
    is_running: bool = Field(description="Whether the VM process is currently active")
    has_gui_window: bool = Field(description="Whether a visible VMware Workstation GUI window exists for this VM")
    window: Optional[WindowInfo] = Field(default=None, description="Win32 GUI window details if open")
    is_fullscreen: bool = Field(default=False, description="Whether VM is displayed in fullscreen mode")
    current_resolution: Optional[str] = Field(default=None, description="Configured or detected resolution (e.g. '1920x1080')")
    vnc_enabled: bool = Field(default=False, description="Whether hypervisor VNC server is enabled in VMX")
    vnc_port: Optional[int] = Field(default=None, description="Port number for VNC RFB protocol")
    supported_screenshot_backends: List[str] = Field(default_factory=list, description="Available capture mechanisms")
    recommended_screenshot_backend: str = Field(default="mks", description="Recommended capture backend")


class ScreenshotResult(BaseModel):
    """Result of a virtual machine screen capture operation."""

    vmx_path: str
    display_name: str
    backend_used: str
    screenshot_path: str
    width: int
    height: int
    file_size_bytes: int
    image_base64: Optional[str] = None
    timestamp: str

    def to_mcp_content(self) -> List[Dict[str, Any]]:
        """Generate multimodal content blocks for direct MCP client rendering."""
        blocks: List[Dict[str, Any]] = [
            {
                "type": "text",
                "text": f"Captured screenshot for VM '{self.display_name}' ({self.width}x{self.height}, {self.backend_used.upper()} backend, {self.file_size_bytes} bytes).",
            }
        ]
        if self.image_base64:
            blocks.append({
                "type": "image",
                "data": self.image_base64,
                "mimeType": "image/png",
            })
        return blocks

    def to_dict(self) -> Dict[str, Any]:
        d = self.model_dump()
        d["content"] = self.to_mcp_content()
        return d
