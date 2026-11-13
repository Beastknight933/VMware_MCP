"""
Build Script for Standalone vmware-host-bridge.exe Windows Executable.
"""

from pathlib import Path
import subprocess
import sys


def build_exe():
    root = Path(__file__).resolve().parent.parent
    spec_path = root / "bridge.spec"

    print("Building standalone vmware-host-bridge.exe via PyInstaller...")
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "-y",
        str(spec_path),
    ]

    res = subprocess.run(cmd, cwd=root)
    if res.returncode == 0:
        exe_path = root / "dist" / "vmware-host-bridge.exe"
        print("=" * 70)
        print(f"BUILD SUCCESSFUL: {exe_path}")
        print("=" * 70)
    else:
        print("=" * 70)
        print(f"BUILD FAILED with returncode {res.returncode}")
        print("=" * 70)
        sys.exit(res.returncode)


if __name__ == "__main__":
    build_exe()
