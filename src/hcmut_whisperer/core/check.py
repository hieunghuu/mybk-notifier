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
MANUAL_CHECK_INTERVAL = timedelta(minutes=5)

Fetch = Callable[[], dict[str, Any]]

DIFFS = {"exams": diff_exams, "classes": diff_classes, "lms": diff_lms}


class NotSignedIn(Exception):
    pass


class CheckedTooRecently(Exception):
    pass


@dataclass
class CheckResult:
    updates: list[Update] = field(default_factory=list)
    baselines: list[str] = field(default_factory=list)
    cached: list[str] = field(default_factory=list)
    failures: dict[str, SourceError] = field(default_factory=dict)


def check_now(store: Store, now: datetime, use_cache: bool) -> CheckResult:
    with store.lock:
        session = store.load_session()
        if session is None:
            raise NotSignedIn
        if not use_cache and next_manual_check(store, now):
            raise CheckedTooRecently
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
                use_cache,
            )
        finally:
            mybk.close()
            lms.close()
            if mybk.session != session:
                store.save_session(mybk.session)


def next_manual_check(store: Store, now: datetime) -> datetime | None:
    """When the user may check again, or None if that is now. A new sign-in may always check."""
    checked_times = [
        datetime.fromisoformat(source["checked_at"])
        for source in store.load_status()["sources"].values()
    ]
    if not checked_times or max(checked_times) > now:
        return None
    allowed_at = max(checked_times) + MANUAL_CHECK_INTERVAL
    return allowed_at if allowed_at > now else None


def run_check(
    store: Store, fetches: dict[str, Fetch], now: datetime, use_cache: bool = True
) -> CheckResult:
    result = CheckResult()
    snapshot = store.load_snapshot()
    for source, fetch in fetches.items():
        previous = snapshot.get(source)
        if use_cache and previous and is_fresh(previous["saved_at"], now):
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
            changes = drop_submitted_reminders(changes, data["assignments"], store.load_submitted())
            data = merge_lms(previous["data"], data)

        if changes:
            updates = [make_update(change, previous["saved_at"], now) for change in changes]
            result.updates += store.add_to_inbox(updates)
        snapshot[source] = {"saved_at": now.isoformat(), "data": data}
        store.save_snapshot(snapshot)
        store.save_source_status(source, now, None)
    return result


def drop_submitted_reminders(
    changes: list[Change], assignments: dict[str, Any], submitted_ids: set[str]
) -> list[Change]:
    # Reminders come from the LMS calendar, which has its own ids. The link is what both share.
    submitted_urls = {
        item["url"] for item_id, item in assignments.items() if item_id in submitted_ids
    } - {None}
    return [
        change
        for change in changes
        if change.type != "deadline_soon" or change.url not in submitted_urls
    ]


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
