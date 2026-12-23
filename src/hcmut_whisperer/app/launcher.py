"""Starts, opens and stops the background process from the command line."""

import subprocess
import sys
import time
import webbrowser

import httpx

from hcmut_whisperer.api.access import COOKIE_NAME, Access
from hcmut_whisperer.api.server import APP_NAME, HOST, PORT
from hcmut_whisperer.app.autostart import app_command
from hcmut_whisperer.core.store import Store
from hcmut_whisperer.messages import message

APP_URL = f"http://{HOST}:{PORT}"
START_TIMEOUT_SECONDS = 20


def create_ui_link(access: Access) -> str:
    return f"{APP_URL}/api/open?code={access.create_code()}"


def start(store: Store) -> int:
    state = find_running_app()
    if state == "other":
        print(message("start.port_taken", port=PORT))
        return 1
    if state == "none":
        launch_detached()
        if not wait_until_running():
            print(message("start.failed", log=store.log_path))
            return 1
    link = create_ui_link(Access(store.load_ui_key()))
    webbrowser.open(link)
    print(message("start.running" if state == "none" else "start.already_running"))
    print(message("start.open_link", url=link))
    return 0


def stop(store: Store) -> int:
    if find_running_app() != "ours":
        print(message("stop.not_running"))
        return 0
    access = Access(store.load_ui_key())
    response = httpx.post(
        f"{APP_URL}/api/quit",
        headers={"Origin": APP_URL},
        cookies={COOKIE_NAME: access.cookie_value},
        timeout=5,
    )
    response.raise_for_status()
    print(message("stop.done"))
    return 0


def find_running_app() -> str:
    try:
        answer = httpx.get(f"{APP_URL}/api/health", timeout=3).json()
    except httpx.ConnectError:
        return "none"
    except (httpx.HTTPError, ValueError):
        return "other"
    return "ours" if answer == {"app": APP_NAME} else "other"


def launch_detached() -> None:
    options = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(app_command(), creationflags=flags, **options)
    else:
        subprocess.Popen(app_command(), start_new_session=True, **options)


def wait_until_running() -> bool:
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if find_running_app() == "ours":
            return True
        time.sleep(0.2)
    return False
