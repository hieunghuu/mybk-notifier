import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import httpx

from hcmut_whisperer.core.auth import renew_mybk_session
from hcmut_whisperer.core.diff import diff_classes, diff_exams, diff_lms, merge_lms
from hcmut_whisperer.core.models import Change, SourceError, Update
from hcmut_whisperer.core.sources.lms import LmsClient
from hcmut_whisperer.core.sources.mybk import MybkClient
from hcmut_whisperer.core.store import Store

CACHE_DURATION = timedelta(minutes=15)

Fetch = Callable[[], dict[str, Any]]

DIFFS = {"exams": diff_exams, "classes": diff_classes, "lms": diff_lms}


class NotSignedIn(Exception):
    pass


@dataclass
class CheckResult:
    updates: list[Update] = field(default_factory=list)
    baselines: list[str] = field(default_factory=list)
    cached: list[str] = field(default_factory=list)
    failures: dict[str, SourceError] = field(default_factory=dict)


def check_now(store: Store, now: datetime) -> CheckResult:
    with store.lock:
        session = store.load_session()
        if session is None:
            raise NotSignedIn
        mybk = MybkClient(session, renew_mybk_session)
        lms = LmsClient(session.lms_token)
        try:
            return run_check(
                store,
                {
                    "exams": mybk.fetch_exams,
                    "classes": mybk.fetch_classes,
                    "lms": lambda: lms.fetch(now),
                },
                now,
            )
        finally:
            mybk.close()
            lms.close()
            if mybk.session != session:
                store.save_session(mybk.session)


def run_check(store: Store, fetches: dict[str, Fetch], now: datetime) -> CheckResult:
    result = CheckResult()
    snapshot = store.load_snapshot()
    for source, fetch in fetches.items():
        previous = snapshot.get(source)
        if previous and is_fresh(previous["saved_at"], now):
            result.cached.append(source)
            continue
        try:
            data, changes = fetch_and_compare(source, fetch, previous)
        except SourceError as error:
            result.failures[source] = error
            store.save_source_status(source, now, error.reason)
            continue

        if previous is None or previous["data"].get("semester") != data.get("semester"):
            result.baselines.append(source)
        elif source == "lms":
            data = merge_lms(previous["data"], data)

        if changes:
            updates = [make_update(change, previous["saved_at"], now) for change in changes]
            result.updates += store.add_to_inbox(updates)
        snapshot[source] = {"saved_at": now.isoformat(), "data": data}
        store.save_snapshot(snapshot)
        store.save_source_status(source, now, None)
    return result


def is_fresh(saved_at: str, now: datetime) -> bool:
    return timedelta(0) <= now - datetime.fromisoformat(saved_at) < CACHE_DURATION


def fetch_and_compare(
    source: str, fetch: Fetch, previous: dict[str, Any] | None
) -> tuple[dict[str, Any], list[Change]]:
    try:
        data = fetch()
        return data, DIFFS[source](previous["data"], data) if previous else []
    except httpx.HTTPStatusError as error:
        raise SourceError("unexpected_response", str(error.response.status_code)) from error
    except httpx.HTTPError as error:
        raise SourceError("unreachable", type(error).__name__) from error
    except (AttributeError, KeyError, StopIteration, TypeError, ValueError) as error:
        raise SourceError("unexpected_response", type(error).__name__) from error


def make_update(change: Change, compared_with: str, now: datetime) -> Update:
    # The snapshot time keeps a retry after a crash identical, yet lets the same change recur later.
    identity = json.dumps(
        [change.type, change.item_id, change.before, change.after, compared_with], sort_keys=True
    )
    return Update(
        id=hashlib.sha256(identity.encode()).hexdigest()[:16],
        type=change.type,
        course_code=change.course_code,
        course_name=change.course_name,
        title=change.title,
        before=change.before,
        after=change.after,
        url=change.url,
        detected_at=now.isoformat(),
        item_id=change.item_id,
    )
