"""Build FiveClickBot as a single .exe (PyInstaller, one-file, no console).

Run: python tools/build_exe.py   (or the VS Code task "FiveClickBot: build .exe")
Result: dist/FiveClickBot_<version>_<YYYYMMDD-HHMM>.exe
(version from lib/app_info.py, date/hour of the build).

Settings are saved in %APPDATA%/FiveClickBot, debug captures next to the
.exe, so copy it anywhere you like.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.app_info import APP_NAME, APP_VERSION  # noqa: E402


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller absent: installation...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", "pyinstaller"])


def main() -> int:
    ensure_pyinstaller()
    exe_name = f"{APP_NAME}_{APP_VERSION}_{datetime.now():%Y%m%d-%H%M}"
    sep = os.pathsep  # ';' on Windows, format "source;destination" for --add-data
    args = [
        sys.executable, "-m", "PyInstaller",
        str(ROOT / "gui.py"),
        "--name", exe_name,
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--icon", str(ROOT / "assets/icon/icon.ico"),
        "--add-data", f"{ROOT / 'assets/icon'}{sep}assets/icon",
        "--add-data", f"{ROOT / 'assets/sound'}{sep}assets/sound",
        "--paths", str(ROOT),
        # Not used by the GUI; keep the .exe small.
        "--exclude-module", "pywinauto",
        "--exclude-module", "comtypes",
        "--exclude-module", "cv2",
        "--exclude-module", "numpy",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
    ]
    print("Build:", " ".join(args[3:]))
    result = subprocess.run(args, cwd=str(ROOT))
    exe = ROOT / "dist" / f"{exe_name}.exe"
    if result.returncode == 0 and exe.exists():
        print(f"\nOK -> {exe}  ({exe.stat().st_size / 1_048_576:.1f} Mo)")
        return 0
    print("\nEchec du build.")
    return result.returncode or 1


if __name__ == "__main__":
    raise SystemExit(main())
