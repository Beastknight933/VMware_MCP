"""
Cross-Platform Build Script for Standalone Binaries.

Builds standalone executables using PyInstaller:
- vmware-mcp: Standalone MCP Server
- vmware-host-bridge: Windows Host Bridge daemon (Windows only)
"""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def build_binary(spec_file: Path) -> bool:
    """Build single executable from spec file."""
    if not spec_file.is_file():
        print(f"Error: Spec file {spec_file} does not exist.", file=sys.stderr)
        return False

    print(f"\nBuilding {spec_file.stem} using PyInstaller...")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", str(spec_file)]
    res = subprocess.run(cmd)
    if res.returncode == 0:
        print(f"Successfully built {spec_file.stem} in dist/")
        return True
    else:
        print(f"PyInstaller build failed with exit code: {res.returncode}", file=sys.stderr)
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Build standalone VMware MCP binaries")
    parser.add_argument(
        "--target",
        choices=["server", "bridge", "all"],
        default="all",
        help="Which binary to build (default: all)",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent

    # Check PyInstaller availability
    try:
        import PyInstaller  # noqa
    except ImportError:
        print("PyInstaller is not installed. Installing...", file=sys.stderr)
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"], check=True)

    success = True
    if args.target in ("server", "all"):
        server_spec = project_root / "server.spec"
        if not build_binary(server_spec):
            success = False

    if args.target in ("bridge", "all"):
        if sys.platform.startswith("win"):
            bridge_spec = project_root / "bridge.spec"
            if not build_binary(bridge_spec):
                success = False
        else:
            print("\nSkipping vmware-host-bridge: Windows Host Bridge is only built on Windows.")

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
