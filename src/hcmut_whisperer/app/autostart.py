import plistlib
import sys
from pathlib import Path

APP_ID = "hcmut-whisperer"
LAUNCH_AGENT_PATH = Path.home() / "Library" / "LaunchAgents" / f"{APP_ID}.plist"
WINDOWS_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def app_command() -> list[str]:
    """The full path of this environment, because autostart does not see the user's PATH."""
    python = Path(sys.executable)
    windowless_python = python.with_name("pythonw.exe")
    if sys.platform == "win32" and windowless_python.exists():
        python = windowless_python
    return [str(python), "-m", "hcmut_whisperer.cli", "start", "--foreground"]


def is_supported() -> bool:
    return sys.platform in ("darwin", "win32")


def is_enabled() -> bool:
    if sys.platform == "darwin":
        return LAUNCH_AGENT_PATH.exists()
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY) as key:
                winreg.QueryValueEx(key, APP_ID)
        except FileNotFoundError:
            return False
        return True
    return False


def enable() -> None:
    if sys.platform == "darwin":
        # Takes effect at the next login. Loading it now would start a second copy.
        LAUNCH_AGENT_PATH.parent.mkdir(parents=True, exist_ok=True)
        agent = {"Label": APP_ID, "ProgramArguments": app_command(), "RunAtLoad": True}
        LAUNCH_AGENT_PATH.write_bytes(plistlib.dumps(agent))
    elif sys.platform == "win32":
        import subprocess
        import winreg

        command = subprocess.list2cmdline(app_command())
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY) as key:
            winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, command)


def disable() -> None:
    if sys.platform == "darwin":
        LAUNCH_AGENT_PATH.unlink(missing_ok=True)
    elif sys.platform == "win32" and is_enabled():
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, APP_ID)
