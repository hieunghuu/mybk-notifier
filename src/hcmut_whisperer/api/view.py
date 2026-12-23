"""Turns stored data into the shapes the web UI draws."""

import re
from datetime import date, datetime, timedelta
from typing import Any

from hcmut_whisperer.core.models import HCMUT_TIMEZONE, Update
from hcmut_whisperer.core.store import Store

EXAMS_PAGE_URL = "https://mybk.hcmut.edu.vn/app/he-thong-quan-ly/sinh-vien/lich-thi"
CLASSES_PAGE_URL = "https://mybk.hcmut.edu.vn/app/he-thong-quan-ly/sinh-vien/tkb"
LMS_COURSE_NAME = re.compile(r"(?P<name>.+?) \((?P<code>[A-Z]{2}\d{4})\)_")
EXAM_TERMS = {"CK": "Cuối kỳ", "GK": "Giữa kỳ"}
UPDATE_TYPES = {
    "exam_changed": "exam",
    "class_changed": "class",
    "new_material": "material",
    "file_updated": "file",
    "announcement": "news",
    "new_assignment": "assignment",
    "deadline_soon": "deadline",
}
SITE_SOURCES = {"myBK": ("exams", "classes"), "LMS": ("lms",)}


def build_state(store: Store, now: datetime) -> dict[str, Any]:
    snapshot = store.load_snapshot()
    inbox = store.load_inbox()
    session = store.load_session()
    exams = snapshot.get("exams", {}).get("data", {"semester": None, "items": {}})
    classes = snapshot.get("classes", {}).get("data", {"semester": None, "items": {}})
    assignments = snapshot.get("lms", {}).get("data", {}).get("assignments", {})
    submitted_ids = store.load_submitted()
    timed_classes, loose_classes = view_classes(classes["items"])
    return {
        "now": to_local_minute(now),
        "account": session.student_code if session else None,
        "sources": view_sources(store.load_status()["sources"], snapshot),
        "semester": classes["semester"] or exams["semester"],
        "updates": [view_update(update, assignments) for update in reversed(inbox)],
        "classes": timed_classes,
        "loose": loose_classes,
        "exams": view_exams(exams["items"], inbox),
        "deadlines": [
            {
                "id": item_id,
                **view_course(item),
                "title": item["title"],
                **view_status(item["status"], item_id in submitted_ids),
                "due": to_local_minute(item["due"]),
                "link": safe_link(item["url"]),
            }
            for item_id, item in assignments.items()
        ],
    }


def view_status(lms_status: str, is_marked: bool) -> dict[str, Any]:
    if is_marked and lms_status not in ("sent", "graded"):
        return {"status": "sent", "marked": True}
    return {"status": lms_status, "marked": False}


def view_sources(statuses: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    sites = {}
    for site, sources in SITE_SOURCES.items():
        failures = [
            statuses[source]["failure"]
            for source in sources
            if source in statuses and statuses[source]["failure"]
        ]
        saved_times = [snapshot[source]["saved_at"] for source in sources if source in snapshot]
        if "session_expired" in failures:
            state = "login"
        elif failures:
            state = "down"
        else:
            state = "ok" if len(saved_times) == len(sources) else "none"
        sites[site] = {
            "state": state,
            "reason": failures[0] if failures else None,
            "savedAt": to_local_minute(min(saved_times)) if saved_times else None,
        }
    return sites


def view_course(item: dict[str, Any] | Update) -> dict[str, str]:
    if isinstance(item, Update):
        name, code = item.course_name, item.course_code
    else:
        name, code = item["course_name"], item["course_code"]
    match = LMS_COURSE_NAME.match(name)
    return {
        "course": match["name"] if match else name,
        "code": match["code"] if match else code,
    }


def view_classes(items: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    timed = []
    loose = []
    for item in items.values():
        for session in item["sessions"]:
            view = {**view_course(item), "group": item["group"], **view_class_session(session)}
            (timed if view["start"] else loose).append(view)
    return timed, loose


def view_class_session(session: dict[str, Any]) -> dict[str, Any]:
    weekday = session["weekday"]
    return {
        "dow": None if weekday is None else (weekday - 1) % 7,
        "start": session["start"],
        "end": session["end"],
        "room": session["room"],
        "campus": (session["campus"] or "").removeprefix("BK-"),
        "dates": class_dates(session),
    }


def class_dates(session: dict[str, Any]) -> list[str]:
    """Week labels are contiguous, so counting from the first one is safe across New Year."""
    if session["weekday"] is None:
        return []
    first_monday = date.fromisocalendar(session["calendar_year"], session["first_week"], 1)
    labels = session["weeks"].strip("|").split("|")
    return [
        (first_monday + timedelta(weeks=week, days=session["weekday"] - 2)).isoformat()
        for week, label in enumerate(labels)
        if label.strip().isdigit()
    ]


def view_exams(items: dict[str, Any], inbox: list[Update]) -> list[dict[str, Any]]:
    latest_changes = {update.item_id: update for update in inbox if update.before}
    exams = []
    for item_id, item in items.items():
        change = latest_changes.get(item_id)
        old_session, _ = changed_sessions(change) if change else (None, None)
        for index, session in enumerate(item["sessions"]):
            view = view_exam_session(session)
            old_room = old_session["room"] if old_session and len(item["sessions"]) == 1 else None
            exams.append(
                {
                    "id": f"{item_id}:{index}",
                    **view_course(item),
                    "term": exam_term(item_id),
                    "group": item["group"],
                    "from": old_room if old_room != view["room"] else None,
                    **view,
                }
            )
    return exams


def exam_term(item_id: str) -> str:
    kind = item_id.rpartition(":")[2]
    return EXAM_TERMS.get(kind, kind)


def view_exam_session(session: dict[str, Any]) -> dict[str, Any]:
    start = end = None
    if session["date"] and session["start"]:
        start_time = datetime.fromisoformat(f"{session['date']}T{session['start']}")
        start = to_local_minute(start_time)
        if session["minutes"]:
            end = to_local_minute(start_time + timedelta(minutes=session["minutes"]))
    return {"date": session["date"], "start": start, "end": end, "room": session["room"]}


def changed_sessions(update: Update) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    before = update.before or []
    after = update.after or []
    removed = [session for session in before if session not in after]
    added = [session for session in after if session not in before]
    return (removed[0] if removed else None, added[0] if added else None)


def view_update(update: Update, assignments: dict[str, Any]) -> dict[str, Any]:
    detected_at = to_local_minute(update.detected_at)
    view = {
        "id": update.id,
        "type": UPDATE_TYPES[update.type],
        "date": detected_at[:10],
        "at": detected_at[11:],
        "read": update.read,
        **view_course(update),
        "name": update.title,
        "link": safe_link(update.url),
    }
    if update.type in ("exam_changed", "class_changed"):
        is_exam = update.type == "exam_changed"
        view_session = view_exam_session if is_exam else view_class_session
        old, new = changed_sessions(update)
        view["old"] = view_session(old) if old else None
        view["new"] = view_session(new) if new else None
        view["term"] = exam_term(update.item_id) if is_exam else None
        view["link"] = EXAMS_PAGE_URL if is_exam else CLASSES_PAGE_URL
    elif update.type == "deadline_soon":
        view["due"] = to_local_minute(update.after["due"])
    elif update.type == "new_assignment":
        assignment = assignments.get(update.item_id)
        view["due"] = to_local_minute(assignment["due"]) if assignment else None
    elif update.after.get("files"):
        view["name"] = ", ".join(path.rpartition("/")[2] for path in update.after["files"])
    return view


def safe_link(url: str | None) -> str | None:
    return url if url and url.startswith("https://") else None


def to_local_minute(moment: datetime | str) -> str:
    if isinstance(moment, str):
        moment = datetime.fromisoformat(moment)
    if moment.tzinfo:
        moment = moment.astimezone(HCMUT_TIMEZONE)
    return moment.strftime("%Y-%m-%dT%H:%M")
