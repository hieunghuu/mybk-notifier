import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from hcmut_whisperer.api.jobs import Jobs
from hcmut_whisperer.core.check import DIFFS
from hcmut_whisperer.core.models import HCMUT_TIMEZONE
from hcmut_whisperer.core.store import Store

TICK_SECONDS = 20
RETRY_INTERVAL = timedelta(minutes=15)
WAKE_GAP = timedelta(minutes=2)
NETWORK_SETTLE_SECONDS = 30


def is_check_due(statuses: dict[str, Any], now: datetime, check_time: str) -> bool:
    hour, minute = map(int, check_time.split(":"))
    latest_slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if latest_slot > now:
        latest_slot -= timedelta(days=1)

    for source in DIFFS:
        status = statuses.get(source)
        if status is None:
            return True
        checked_at = datetime.fromisoformat(status["checked_at"])
        if checked_at < latest_slot:
            return True
        if status["failure"] == "unreachable" and now - checked_at >= RETRY_INTERVAL:
            return True
    return False


class Scheduler:
    """Compares the wall clock with the last check, so sleep and restarts need no special case."""

    def __init__(self, store: Store, jobs: Jobs, on_tick: Callable[[], None]) -> None:
        self._store = store
        self._jobs = jobs
        self._on_tick = on_tick
        self._last_attempt: datetime | None = None
        self._stopped = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, name="scheduler", daemon=True).start()

    def stop(self) -> None:
        self._stopped.set()

    def tick(self, now: datetime) -> bool:
        if self._jobs.running or not self._store.session_path.exists():
            return False
        if self._last_attempt and now - self._last_attempt < RETRY_INTERVAL:
            return False
        settings = self._store.load_settings()
        if not settings.setup_done:
            return False
        if not is_check_due(self._store.load_status()["sources"], now, settings.check_time):
            return False
        self._last_attempt = now
        return self._jobs.start("scheduled", use_cache=True)

    def _loop(self) -> None:
        previous_tick = datetime.now(HCMUT_TIMEZONE)
        while not self._stopped.is_set():
            now = datetime.now(HCMUT_TIMEZONE)
            just_woke_up = now - previous_tick > WAKE_GAP
            if just_woke_up:
                self._stopped.wait(NETWORK_SETTLE_SECONDS)
                now = datetime.now(HCMUT_TIMEZONE)
            previous_tick = now
            self.tick(now)
            self._on_tick()
            self._stopped.wait(TICK_SECONDS)
