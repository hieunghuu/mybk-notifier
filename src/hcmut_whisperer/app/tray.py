import logging
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from importlib.resources import files
from typing import Any

import pystray
from PIL import Image, ImageDraw

from hcmut_whisperer.api.jobs import Jobs
from hcmut_whisperer.core.check import next_manual_check
from hcmut_whisperer.core.models import HCMUT_TIMEZONE
from hcmut_whisperer.core.store import Store
from hcmut_whisperer.messages import message

logger = logging.getLogger(__name__)
APP_TITLE = "hcmut whisperer"
BADGE_COLOR = "#e0263c"


class Tray:
    """The menu bar icon. `run` must own the main thread on macOS."""

    def __init__(
        self, store: Store, jobs: Jobs, open_ui: Callable[[], None], quit_app: Callable[[], None]
    ) -> None:
        self._store = store
        self._jobs = jobs
        self._shown_state: tuple[Any, ...] | None = None
        with files("hcmut_whisperer.app").joinpath("icon.png").open("rb") as file:
            self._plain_image = Image.open(file).convert("RGBA")
        self._badge_image = add_badge(self._plain_image)

        if sys.platform == "darwin":
            import AppKit

            application = AppKit.NSApplication.sharedApplication()
            application.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)

        item = pystray.MenuItem
        self._icon = pystray.Icon(
            "hcmut-whisperer",
            self._plain_image,
            APP_TITLE,
            pystray.Menu(
                item(lambda _: self._status_text(), None, enabled=False),
                item(lambda _: self._text("tray.open"), lambda: open_ui(), default=True),
                item(
                    lambda _: self._text("tray.check"),
                    lambda: jobs.start("check", announce=True),
                    enabled=lambda _: self._can_check(),
                ),
                item(
                    lambda _: self._text("tray.login"),
                    lambda: jobs.start("login"),
                    visible=lambda _: self._needs_sign_in(),
                    enabled=lambda _: jobs.running is None,
                ),
                pystray.Menu.SEPARATOR,
                item(
                    lambda _: self._text("tray.mcp"),
                    self._switch_mcp,
                    checked=lambda _: store.load_settings().mcp,
                ),
                item(lambda _: self._text("tray.quit"), lambda: quit_app()),
            ),
        )

    def run(self) -> None:
        self._icon.run(setup=self._show)

    def stop(self) -> None:
        run_on_main_thread(self._icon.stop)

    def refresh(self) -> None:
        run_on_main_thread(self._refresh)

    def notify(self, title: str, text: str) -> None:
        try:
            self._icon.notify(text, title)
        except (OSError, subprocess.CalledProcessError) as error:
            logger.warning("notification failed: %s", type(error).__name__)

    def _show(self, icon: Any) -> None:
        def show() -> None:
            icon.visible = True
            self._refresh()

        run_on_main_thread(show)

    def _refresh(self) -> None:
        unread_count = self._unread_count()
        state = (
            unread_count,
            self._jobs.running,
            self._needs_sign_in(),
            self._can_check(),
            self._store.load_settings(),
        )
        if state == self._shown_state:
            return
        self._shown_state = state
        self._icon.icon = self._badge_image if unread_count else self._plain_image
        self._icon.title = f"{APP_TITLE}: {self._status_text()}"
        self._icon.update_menu()

    def _switch_mcp(self) -> None:
        settings = self._store.load_settings()
        self._store.save_settings(replace(settings, mcp=not settings.mcp))
        self.refresh()

    def _status_text(self) -> str:
        if self._jobs.running == "login":
            return self._text("tray.signing_in")
        if self._jobs.running:
            return self._text("tray.checking")
        if self._needs_sign_in():
            return self._text("tray.sign_in_needed")
        unread_count = self._unread_count()
        if unread_count:
            return self._text("tray.unread", count=unread_count)
        return self._text("tray.nothing")

    def _unread_count(self) -> int:
        return sum(not update.read for update in self._store.load_inbox())

    def _can_check(self) -> bool:
        is_too_soon = next_manual_check(self._store, datetime.now(HCMUT_TIMEZONE)) is not None
        return self._jobs.running is None and self._is_signed_in() and not is_too_soon

    def _is_signed_in(self) -> bool:
        return self._store.session_path.exists()

    def _needs_sign_in(self) -> bool:
        sources = self._store.load_status()["sources"].values()
        is_expired = any(source["failure"] == "session_expired" for source in sources)
        return is_expired or not self._is_signed_in()

    def _text(self, key: str, **values: object) -> str:
        return message(key, self._store.load_settings().language, **values)


def add_badge(image: Image.Image) -> Image.Image:
    badged = image.copy()
    size = badged.width
    ImageDraw.Draw(badged).ellipse(
        (size * 0.58, 0, size - 1, size * 0.42), fill=BADGE_COLOR, outline="white", width=size // 24
    )
    return badged


def run_on_main_thread(action: Callable[[], None]) -> None:
    if sys.platform == "darwin":
        from PyObjCTools import AppHelper

        AppHelper.callAfter(action)
    else:
        action()
