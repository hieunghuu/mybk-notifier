import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from filelock import Timeout

from hcmut_whisperer.core.auth import SignInError, sign_in_in_child_process
from hcmut_whisperer.core.check import CheckedTooRecently, CheckResult, NotSignedIn, check_now
from hcmut_whisperer.core.models import HCMUT_TIMEZONE, Session
from hcmut_whisperer.core.store import Store

logger = logging.getLogger(__name__)
SESSION_LOCK_TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class JobOutcome:
    kind: str
    announce: bool
    reason: str | None
    result: CheckResult | None


class Jobs:
    """Runs one slow task at a time, outside the web request that asked for it."""

    def __init__(
        self,
        store: Store,
        sign_in: Callable[[], Session] = sign_in_in_child_process,
        check: Callable[[Store, datetime, bool], CheckResult] = check_now,
    ) -> None:
        self._store = store
        self._sign_in = sign_in
        self._check = check
        self._lock = threading.Lock()
        self._finished_count = 0
        self.running: str | None = None
        self.last: dict[str, Any] | None = None
        self.on_change: Callable[[], None] = lambda: None
        self.on_finish: Callable[[JobOutcome], None] = lambda _: None

    def start(self, kind: str, announce: bool = False, use_cache: bool = False) -> bool:
        """`announce` asks for a notification even when nothing changed."""
        with self._lock:
            if self.running:
                return False
            self.running = kind
        threading.Thread(target=self._run, args=(kind, announce, use_cache), daemon=True).start()
        self.on_change()
        return True

    def _run(self, kind: str, announce: bool, use_cache: bool) -> None:
        reason = None
        result = None
        try:
            if kind == "login":
                session = self._sign_in()
                with self._store.lock.acquire(timeout=SESSION_LOCK_TIMEOUT_SECONDS):
                    self._store.start_session(session)
                self.running = "check"
                self.on_change()
            result = self._check(self._store, datetime.now(HCMUT_TIMEZONE), use_cache)
            if result.cached and not result.failures and not result.updates:
                reason = "cached"
        except SignInError as error:
            reason = error.reason
        except NotSignedIn:
            reason = "not_signed_in"
        except CheckedTooRecently:
            reason = "too_soon"
        except Timeout:
            reason = "busy"
        except Exception as error:  # noqa: BLE001
            # The message may hold a URL with the student number, so only the type is logged.
            logger.error("%s failed: %s", kind, type(error).__name__)
            reason = "unexpected"
        with self._lock:
            self._finished_count += 1
            self.last = {
                "id": self._finished_count,
                "kind": kind,
                "reason": reason,
                "updates": len(result.updates) if result else 0,
            }
            self.running = None
        log_outcome(kind, reason, result)
        self.on_change()
        self.on_finish(JobOutcome(kind, announce, reason, result))


def log_outcome(kind: str, reason: str | None, result: CheckResult | None) -> None:
    if result is None:
        logger.info("%s: %s", kind, reason)
        return
    parts = [f"{len(result.updates)} updates"]
    parts += [f"{source} {error}" for source, error in result.failures.items()]
    if result.cached:
        parts.append(f"not fetched again: {', '.join(result.cached)}")
    logger.info("%s: %s", kind, "; ".join(parts))
