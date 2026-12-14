"""Launch the daily Personal Skills toolbar without showing a console."""

import ctypes
import os
from pathlib import Path
import subprocess
import sys


def main():
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    launcher = Path(__file__).with_name("Launch.ps1")
    command = [str(powershell), "-NoProfile", "-NonInteractive", "-File", str(launcher),
               "-Background", "-Daily", "-Wait", "120", *sys.argv[1:]]
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as exc:
        error = str(exc)
    else:
        if result.returncode == 0:
            return 0
        error = result.stdout.strip()[-2000:] or f"启动器退出，错误代码 {result.returncode}。"
    ctypes.windll.user32.MessageBoxW(None, error, "Personal Skills 工具栏启动失败", 0x10)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
