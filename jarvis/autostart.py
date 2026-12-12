"""Start JARVIS at login (per user, no administrator rights)."""
import os
import platform
import sys
from pathlib import Path
from xml.sax.saxutils import escape


def entry(system: str, home: Path, python: str, app_dir: Path):
    """Return (file path, file content) for this operating system."""
    if system == "Linux":
        return (home / ".config/autostart/jarvis.desktop",
                "[Desktop Entry]\nType=Application\nName=JARVIS\n"
                f'Exec="{python}" -m jarvis --no-browser\nPath={app_dir}\n')
    if system == "Darwin":
        args = "".join(f"<string>{escape(a)}</string>" for a in (python, "-m", "jarvis", "--no-browser"))
        return (home / "Library/LaunchAgents/local.jarvis.plist",
                '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict>'
                "<key>Label</key><string>local.jarvis</string>"
                f"<key>ProgramArguments</key><array>{args}</array>"
                f"<key>WorkingDirectory</key><string>{escape(str(app_dir))}</string>"
                "<key>RunAtLoad</key><true/></dict></plist>\n")
    if system == "Windows":
        appdata = Path(os.environ.get("APPDATA", home / "AppData/Roaming"))
        pythonw = python.replace("python.exe", "pythonw.exe")
        return (appdata / "Microsoft/Windows/Start Menu/Programs/Startup/jarvis.cmd",
                f'@echo off\r\ncd /d "{app_dir}"\r\nstart "" "{pythonw}" -m jarvis --no-browser\r\n')
    raise ValueError(f"autostart is not supported on {system}")


def set_autostart(enable: bool) -> str:
    app = Path(__file__).resolve().parent.parent
    if not app.is_dir():
        raise ValueError("autostart needs the unzipped folder, not the .pyz file")
    path, content = entry(platform.system(), Path.home(), sys.executable, app)
    if enable:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="")
        return f"Created {path}"
    path.unlink(missing_ok=True)
    return f"Removed {path}"
