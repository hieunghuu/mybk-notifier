from dataclasses import dataclass, field
from datetime import timedelta, timezone
from typing import Any

HCMUT_TIMEZONE = timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh")


class SourceError(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class SessionExpired(SourceError):
    def __init__(self, detail: str = "") -> None:
        super().__init__("session_expired", detail)


@dataclass(frozen=True)
class Session:
    mybk_token: str = field(repr=False)
    internal_id: str = field(repr=False)
    student_code: str = field(repr=False)
    lms_token: str = field(repr=False)
    cookies: list[dict[str, Any]] = field(repr=False)


@dataclass(frozen=True)
class Change:
    type: str
    item_id: str
    course_code: str
    course_name: str
    title: str
    before: Any
    after: Any
    url: str | None = None


@dataclass(frozen=True)
class Update:
    id: str
    type: str
    course_code: str
    course_name: str
    title: str
    before: Any
    after: Any
    url: str | None
    detected_at: str
    item_id: str = ""
    read: bool = False
