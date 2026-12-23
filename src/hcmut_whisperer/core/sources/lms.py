import time
from datetime import datetime, timedelta
from typing import Any

import httpx

from hcmut_whisperer.core.models import HCMUT_TIMEZONE, SessionExpired, SourceError

LMS_URL = "https://lms.hcmut.edu.vn"
REST_PATH = "/webservice/rest/server.php"
DEADLINE_WINDOW = timedelta(days=3)
ASSIGNMENT_HISTORY = timedelta(days=30)
EVENT_HORIZON = timedelta(days=120)
FORUM_NEWEST_FIRST = 3
FORUM_PAGE_SIZE = 20


class MoodleError(SourceError):
    def __init__(self, function: str, error_code: str | None) -> None:
        super().__init__("unexpected_response", f"{function} {error_code}")


class LmsClient:
    def __init__(
        self,
        token: str,
        transport: httpx.BaseTransport | None = None,
        pause_seconds: float = 0.3,
    ) -> None:
        self._token = token
        self._pause_seconds = pause_seconds
        self._http = httpx.Client(base_url=LMS_URL, timeout=30, transport=transport)

    def close(self) -> None:
        self._http.close()

    def fetch(self, now: datetime) -> dict[str, Any]:
        result = self._call(
            "core_course_get_enrolled_courses_by_timeline_classification",
            classification="inprogress",
            limit=0,
        )
        return {
            "courses": {
                str(course["id"]): self._fetch_course(course) for course in result["courses"]
            },
            "deadlines": self._fetch_deadlines(now),
            "assignments": self._fetch_assignments(result["courses"], now),
        }

    def _fetch_assignments(self, courses: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
        earliest_due = (now - ASSIGNMENT_HISTORY).timestamp()
        course_ids = {f"courseids[{i}]": course["id"] for i, course in enumerate(courses)}
        if not course_ids:
            return {}
        result = self._call("mod_assign_get_assignments", **course_ids)
        items = {
            f"module:{assignment['cmid']}": {
                "course_code": course["shortname"],
                "course_name": course["fullname"],
                "title": assignment["name"],
                "due": to_iso(assignment["duedate"]),
                "url": f"{LMS_URL}/mod/assign/view.php?id={assignment['cmid']}",
                "status": self._fetch_submission_status(assignment["id"]),
            }
            for course in result["courses"]
            for assignment in course["assignments"]
            if assignment["duedate"] >= earliest_due and not assignment.get("nosubmissions")
        }
        # Quizzes and other activities only appear in the calendar while they still need work.
        for event in self._fetch_events(now - ASSIGNMENT_HISTORY, now + EVENT_HORIZON):
            if event.get("modulename") != "assign":
                items[f"event:{event['id']}"] = {**parse_event(event), "status": "todo"}
        return items

    def _fetch_submission_status(self, assignment_id: int) -> str:
        try:
            result = self._call("mod_assign_get_submission_status", assignid=assignment_id)
        except MoodleError:
            return "unknown"
        attempt = result.get("lastattempt")
        if not attempt:
            return "unknown"
        if attempt.get("gradingstatus") in ("graded", "released"):
            return "graded"
        submission = attempt.get("teamsubmission") or attempt.get("submission") or {}
        return {"submitted": "sent", "draft": "draft"}.get(submission.get("status"), "todo")

    def _fetch_course(self, course: dict[str, Any]) -> dict[str, Any]:
        sections = self._call("core_course_get_contents", courseid=course["id"])
        modules = [
            module
            for section in sections
            for module in section["modules"]
            if module.get("uservisible", True)
        ]
        forums = {}
        for module in modules:
            if module["modname"] != "forum":
                continue
            discussions = self._fetch_discussions(module["instance"])
            if discussions is not None:
                forums[str(module["id"])] = discussions
        return {
            "course_code": course["shortname"],
            "course_name": course["fullname"],
            "modules": {str(module["id"]): parse_module(module) for module in modules},
            "forums": forums,
        }

    def _fetch_discussions(self, forum_id: int) -> dict[str, Any] | None:
        try:
            result = self._call(
                "mod_forum_get_forum_discussions",
                forumid=forum_id,
                sortorder=FORUM_NEWEST_FIRST,
                page=0,
                perpage=FORUM_PAGE_SIZE,
            )
        except MoodleError:
            return None
        return {
            str(discussion["discussion"]): {
                "title": discussion["name"],
                "modified": discussion["modified"],
                "url": f"{LMS_URL}/mod/forum/discuss.php?d={discussion['discussion']}",
            }
            for discussion in result["discussions"]
        }

    def _fetch_deadlines(self, now: datetime) -> dict[str, Any]:
        return {
            f"{event['id']}:{event['timesort']}": parse_event(event)
            for event in self._fetch_events(now, now + DEADLINE_WINDOW)
        }

    def _fetch_events(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        # shortcut: Moodle returns at most 50 events, page with aftereventid if students exceed it.
        result = self._call(
            "core_calendar_get_action_events_by_timesort",
            timesortfrom=int(start.timestamp()),
            timesortto=int(end.timestamp()),
            limitnum=50,
        )
        return result["events"]

    def _call(self, function: str, **params: str | int) -> Any:
        time.sleep(self._pause_seconds)
        response = self._http.post(
            REST_PATH,
            data={
                "wstoken": self._token,
                "wsfunction": function,
                "moodlewsrestformat": "json",
                **params,
            },
        )
        if response.status_code != 200:
            raise SourceError("unexpected_response", f"{function} status {response.status_code}")
        result = response.json()
        if isinstance(result, dict) and "exception" in result:
            if result.get("errorcode") == "invalidtoken":
                raise SessionExpired("lms")
            raise MoodleError(function, result.get("errorcode"))
        return result


def to_iso(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, HCMUT_TIMEZONE).isoformat()


def parse_event(event: dict[str, Any]) -> dict[str, Any]:
    course = event.get("course") or {}
    return {
        "course_code": course.get("shortname", ""),
        "course_name": course.get("fullname", ""),
        "title": event.get("activityname") or event["name"],
        "due": to_iso(event["timesort"]),
        "url": event.get("url"),
    }


def parse_module(module: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": module["name"],
        "kind": module["modname"],
        "url": module.get("url"),
        "files": {
            f"{content.get('filepath') or '/'}{content['filename']}": content["timemodified"] or 0
            for content in module.get("contents") or []
            if content["type"] == "file"
        },
    }
