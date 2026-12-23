from hcmut_whisperer.api.jobs import JobOutcome
from hcmut_whisperer.api.view import view_course
from hcmut_whisperer.core.store import Settings
from hcmut_whisperer.messages import message

MAX_LINES = 3
IMPORTANCE = [
    "exam_changed",
    "deadline_soon",
    "class_changed",
    "new_assignment",
    "announcement",
    "new_material",
    "file_updated",
]


def compose_notification(outcome: JobOutcome, settings: Settings) -> tuple[str, str] | None:
    """One combined message per check, or None when there is nothing worth interrupting for."""
    language = settings.language
    if not settings.notify and not outcome.announce:
        return None

    result = outcome.result
    if result and result.updates:
        updates = sorted(result.updates, key=lambda update: IMPORTANCE.index(update.type))
        lines = [
            f"{message(f'type.{update.type}', language)}: {view_course(update)['course']}"
            for update in updates[:MAX_LINES]
        ]
        if len(updates) > MAX_LINES:
            lines.append(message("notify.more", language, count=len(updates) - MAX_LINES))
        return message("notify.updates", language, count=len(updates)), "\n".join(lines)

    failures = result.failures.values() if result else []
    session_expired = any(failure.reason == "session_expired" for failure in failures)
    if session_expired and (outcome.kind == "scheduled" or outcome.announce):
        return message("notify.expired", language), message("notify.expired_help", language)

    if not outcome.announce:
        return None
    if failures or outcome.reason not in (None, "cached", "too_soon"):
        return message("notify.failed", language), message("notify.failed_help", language)
    return message("notify.nothing", language), message("notify.nothing_help", language)
