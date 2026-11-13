"""
Multi-Tiered Virtual Machine Screen Capture Engine.
Supports Headless MKS Capture, VMware Tools Capture, and Win32 Window Grabbing with Multimodal Base64 Encoding.
"""

import base64
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import tempfile
import time
from typing import Optional, Tuple
from PIL import Image

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.gui.models import ScreenshotResult
from vmware_mcp.gui.window import VMWindowController
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.parser import VMXParser


class ScreenshotEngine:
    """Captures guest screen via MKS hypervisor framebuffer, VMware Tools, or Win32 desktop graphics."""

    PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

    @classmethod
    def _verify_png_file(cls, path: Path) -> Tuple[int, int, int]:
        """
        Validate that the file exists, has valid PNG magic bytes, and read dimensions.
        Returns: (width, height, file_size_bytes)
        """
        if not path.is_file():
            raise FileNotFoundError(f"Screenshot output file was not created: {path}")

        size = path.stat().st_size
        if size < 100:
            raise VMwareMCPError(
                message=f"Screenshot file {path.name} is corrupted or empty ({size} bytes).",
                code="ERR_SCREENSHOT_CORRUPT",
                category="EXECUTION",
            )

        with open(path, "rb") as f:
            header = f.read(8)
            if header != cls.PNG_MAGIC:
                # Still try opening with PIL in case VMware emitted a BMP or JPEG
                f.seek(0)

        with Image.open(path) as img:
            width, height = img.size

        return width, height, size

    @classmethod
    async def capture_via_mks(cls, vmx_path: Path, output_file: Path) -> Tuple[int, int, int]:
        """Capture screenshot via vmcli MKS captureScreenshot (headless, BIOS/boot capable)."""
        env = EnvironmentDetector.detect()
        vmcli_bin = env.binaries.get("vmcli.exe") or env.binaries.get("vmcli")
        if not vmcli_bin or not vmcli_bin.exists:
            raise VMwareMCPError(
                message="vmcli is required for direct MKS screen capture.",
                code="ERR_VMCLI_NOT_FOUND",
                category="DISCOVERY",
            )

        cmd = [
            str(vmcli_bin.path),
            str(vmx_path.resolve()),
            "MKS",
            "captureScreenshot",
            str(output_file.resolve()),
        ]

        res = await process_runner.run(cmd, timeout=15.0)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"MKS screenshot capture failed: {res.stderr or res.stdout}",
                code="ERR_MKS_CAPTURE_FAILED",
                category="EXECUTION",
            )

        return cls._verify_png_file(output_file)

    @classmethod
    async def capture_via_window_surface(cls, vmx_path: Path, output_file: Path) -> Tuple[int, int, int]:
        """
        Capture the guest viewport surface directly using Win32 PrintWindow / GDI (Windows)
        or native Linux window capture (maim / import / scrot / grim).
        Does not require VMware Tools or vmcli.
        """
        import sys
        if sys.platform.startswith("linux"):
            from vmware_mcp.gui.linux_gui import LinuxGUIController
            windows = await LinuxGUIController.list_vmware_windows()
            wid = windows[0].hwnd if windows else 0
            return await LinuxGUIController.capture_window_screenshot(wid, output_file)

        import ctypes
        try:
            import win32gui
            import win32ui
            import win32con
        except ImportError:
            raise VMwareMCPError("Win32 UI packages not installed for window surface capture.", code="ERR_WIN32_UNAVAILABLE")

        surface = VMWindowController.resolve_vm_surface(vmx_path)
        if not surface:
            raise VMwareMCPError(f"Could not locate VMware Workstation window for '{vmx_path.name}'.", code="ERR_WINDOW_NOT_FOUND")

        target_hwnd = surface.viewport_hwnd or surface.main_window_hwnd
        width = surface.viewport_rect.get("width", 0)
        height = surface.viewport_rect.get("height", 0)

        if width <= 0 or height <= 0:
            c_rect = win32gui.GetClientRect(target_hwnd)
            width, height = c_rect[2], c_rect[3]

        if width <= 0 or height <= 0:
            raise VMwareMCPError("Target viewport window has zero width or height.", code="ERR_ZERO_DIMENSIONS")

        # Create memory DC and compatible bitmap
        hwnd_dc = win32gui.GetWindowDC(target_hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()

        save_bitmap = win32ui.CreateBitmap()
        save_bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
        save_dc.SelectObject(save_bitmap)

        # PrintWindow with PW_RENDERFULLCONTENT (0x02)
        PW_RENDERFULLCONTENT = 2
        res = ctypes.windll.user32.PrintWindow(target_hwnd, save_dc.GetSafeHdc(), PW_RENDERFULLCONTENT)
        if res == 0:
            ctypes.windll.user32.PrintWindow(target_hwnd, save_dc.GetSafeHdc(), 0)

        bmp_info = save_bitmap.GetInfo()
        bmp_bits = save_bitmap.GetBitmapBits(True)

        img = Image.frombuffer(
            "RGB",
            (bmp_info["bmWidth"], bmp_info["bmHeight"]),
            bmp_bits,
            "raw",
            "BGRX",
            0,
            1,
        )

        win32gui.DeleteObject(save_bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(target_hwnd, hwnd_dc)

        output_file.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(output_file), "PNG")
        return cls._verify_png_file(output_file)

    @classmethod
    async def capture_via_tools(
        cls,
        vmx_path: Path,
        output_file: Path,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Tuple[int, int, int]:
        """Capture screenshot via vmrun captureScreen (requires VMware Tools and interactive session)."""
        env = EnvironmentDetector.detect()
        vmrun_bin = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
        if not vmrun_bin or not vmrun_bin.exists:
            raise VMwareMCPError(
                message="vmrun is required for VMware Tools screen capture.",
                code="ERR_VMRUN_NOT_FOUND",
                category="DISCOVERY",
            )

        cmd = [str(vmrun_bin.path), "-T", "ws"]
        if username:
            cmd.extend(["-gu", username])
        if password:
            cmd.extend(["-gp", password])

        cmd.extend(["captureScreen", str(vmx_path.resolve()), str(output_file.resolve())])

        res = await process_runner.run(cmd, timeout=20.0)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"VMware Tools screen capture failed: {res.stderr or res.stdout}",
                code="ERR_TOOLS_CAPTURE_FAILED",
                category="EXECUTION",
            )

        return cls._verify_png_file(output_file)

    @classmethod
    async def capture_via_window_surface(cls, vmx_path: Path, output_file: Path) -> Tuple[int, int, int]:
        """
        Capture the guest viewport surface directly using Win32 PrintWindow / GDI (Windows)
        or native Linux window capture (maim / import / scrot / grim).
        Does not require VMware Tools or vmcli.
        """
        import sys
        if sys.platform.startswith("linux"):
            from vmware_mcp.gui.linux_gui import LinuxGUIController
            windows = await LinuxGUIController.list_vmware_windows()
            wid = windows[0].hwnd if windows else 0
            return await LinuxGUIController.capture_window_screenshot(wid, output_file)

        import ctypes
        try:
            import win32gui
            import win32ui
            import win32con
        except ImportError:
            raise VMwareMCPError("Win32 UI packages not installed for window surface capture.", code="ERR_WIN32_UNAVAILABLE")

        surface = VMWindowController.resolve_vm_surface(vmx_path)
        if not surface:
            raise VMwareMCPError(f"Could not locate VMware Workstation window for '{vmx_path.name}'.", code="ERR_WINDOW_NOT_FOUND")

        target_hwnd = surface.viewport_hwnd or surface.main_window_hwnd
        width = surface.viewport_rect.get("width", 0)
        height = surface.viewport_rect.get("height", 0)

        if width <= 0 or height <= 0:
            c_rect = win32gui.GetClientRect(target_hwnd)
            width, height = c_rect[2], c_rect[3]

        if width <= 0 or height <= 0:
            raise VMwareMCPError("Target viewport window has zero width or height.", code="ERR_ZERO_DIMENSIONS")

        # Create memory DC and compatible bitmap
        hwnd_dc = win32gui.GetWindowDC(target_hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()

        save_bitmap = win32ui.CreateBitmap()
        save_bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
        save_dc.SelectObject(save_bitmap)

        # PrintWindow with PW_RENDERFULLCONTENT (0x02)
        PW_RENDERFULLCONTENT = 2
        res = ctypes.windll.user32.PrintWindow(target_hwnd, save_dc.GetSafeHdc(), PW_RENDERFULLCONTENT)
        if res == 0:
            ctypes.windll.user32.PrintWindow(target_hwnd, save_dc.GetSafeHdc(), 0)

        bmp_info = save_bitmap.GetInfo()
        bmp_bits = save_bitmap.GetBitmapBits(True)

        img = Image.frombuffer(
            "RGB",
            (bmp_info["bmWidth"], bmp_info["bmHeight"]),
            bmp_bits,
            "raw",
            "BGRX",
            0,
            1,
        )

        win32gui.DeleteObject(save_bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(target_hwnd, hwnd_dc)

        output_file.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(output_file), "PNG")
        return cls._verify_png_file(output_file)

    @classmethod
    async def capture(
        cls,
        vmx_path: Path,
        output_path: Optional[Path] = None,
        backend: str = "auto",
        username: Optional[str] = None,
        password: Optional[str] = None,
        include_base64: bool = True,
    ) -> ScreenshotResult:
        """
        Capture current virtual machine display frame with automatic fallback.

        Args:
            vmx_path: Target .vmx file.
            output_path: Optional destination .png path.
            backend: 'auto', 'mks', or 'tools'.
            username: Optional guest user for Tools backend.
            password: Optional guest password for Tools backend.
            include_base64: Whether to include base64-encoded image string for MCP clients.
        """
        norm_vmx = vmx_path.resolve()
        entries = VMXParser.parse_file(norm_vmx)
        display_name = entries.get("displayName", norm_vmx.stem)

        # Verify VM is running
        state = await StateInspector.inspect(norm_vmx)
        if state.power_state != "on":
            raise VMwareMCPError(
                message=f"Cannot capture screenshot: Virtual machine '{display_name}' is currently {state.power_state.upper()}.",
                code="ERR_VM_NOT_RUNNING",
                category="STATE",
                remediation="Power on the virtual machine before capturing screenshots.",
            )

        if not output_path:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            temp_dir = norm_vmx.parent / "screenshots"
            temp_dir.mkdir(parents=True, exist_ok=True)
            target_file = temp_dir / f"{norm_vmx.stem}_{ts}.png"
        else:
            target_file = Path(output_path).resolve()
            target_file.parent.mkdir(parents=True, exist_ok=True)

        chosen_backend = backend.lower()
        width, height, size = 0, 0, 0
        used_backend = "mks"

        if chosen_backend == "tools":
            width, height, size = await cls.capture_via_tools(norm_vmx, target_file, username, password)
            used_backend = "tools"
        elif chosen_backend == "mks":
            width, height, size = await cls.capture_via_mks(norm_vmx, target_file)
            used_backend = "mks"
        elif chosen_backend in ("win32", "window", "gdi"):
            width, height, size = await cls.capture_via_window_surface(norm_vmx, target_file)
            used_backend = "win32"
        else:
            # Auto: Prefer MKS (headless, OS agnostic), fallback to Win32 window surface, then Tools
            try:
                width, height, size = await cls.capture_via_mks(norm_vmx, target_file)
                used_backend = "mks"
            except Exception as e_mks:
                logger.debug(f"MKS capture unavailable ({e_mks}), attempting Win32 window surface fallback...")
                try:
                    width, height, size = await cls.capture_via_window_surface(norm_vmx, target_file)
                    used_backend = "win32"
                except Exception as e_win32:
                    logger.debug(f"Win32 window grab unavailable ({e_win32}), attempting VMware Tools fallback...")
                    width, height, size = await cls.capture_via_tools(norm_vmx, target_file, username, password)
                    used_backend = "tools"

        # Generate Base64
        b64_str: Optional[str] = None
        if include_base64 and target_file.is_file():
            with open(target_file, "rb") as f:
                b64_str = base64.b64encode(f.read()).decode("ascii")

        return ScreenshotResult(
            vmx_path=str(norm_vmx),
            display_name=display_name,
            backend_used=used_backend,
            screenshot_path=str(target_file),
            width=width,
            height=height,
            file_size_bytes=size,
            image_base64=b64_str,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
