import re
from collections.abc import Callable
from functools import cached_property
from typing import Any

import httpx

from hcmut_whisperer.core.models import Session, SessionExpired, SourceError

MYBK_URL = "https://mybk.hcmut.edu.vn"
SEMESTERS_PATH = "/api/v1/semester-year/short"
CLASSES_PATH = "/api/v1/student/schedule"
EXAMS_PATH = "/api/thoi-khoa-bieu/lich-thi-sinh-vien/v1"
NO_FIXED_DAY = 0


class MybkClient:
    def __init__(
        self,
        session: Session,
        renew_session: Callable[[Session], Session],
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.session = session
        self._renew_session = renew_session
        self._was_renewed = False
        self._http = httpx.Client(base_url=MYBK_URL, timeout=30, transport=transport)

    def close(self) -> None:
        self._http.close()

    @cached_property
    def semester(self) -> str:
        semesters = self._get(SEMESTERS_PATH)
        return next(str(semester["code"]) for semester in semesters if semester["isCurrent"])

    def fetch_classes(self) -> dict[str, Any]:
        rows = self._get(
            CLASSES_PATH, studentId=self.session.internal_id, semesterYear=self.semester
        )
        return {"semester": self.semester, "items": parse_classes(rows)}

    def fetch_exams(self) -> dict[str, Any]:
        result = self._get(
            EXAMS_PATH,
            masv=self.session.student_code,
            namhoc=self.semester[:4],
            hocky=self.semester[4:],
        )
        return {"semester": self.semester, "items": parse_exams(result["data"])}

    def _get(self, path: str, **params: str) -> Any:
        response = self._send(path, params)
        if response.status_code == 401 and not self._was_renewed:
            self.session = self._renew_session(self.session)
            self._was_renewed = True
            response = self._send(path, params)
        if response.status_code == 401:
            raise SessionExpired(path)
        if response.status_code != 200:
            raise SourceError("unexpected_response", f"{path} status {response.status_code}")
        result = response.json()
        if str(result["code"]) != "200":
            raise SourceError("unexpected_response", f"{path} code {result['code']}")
        return result["data"]

    def _send(self, path: str, params: dict[str, str]) -> httpx.Response:
        return self._http.get(
            path, params=params, headers={"Authorization": self.session.mybk_token}
        )


def parse_classes(rows: list[dict[str, Any]]) -> dict[str, Any]:
    items: dict[str, Any] = {}
    for row in rows:
        code = row["subject"]["code"]
        group = row["subjectClassGroup"]["classGroup"]
        room = row["room"] or {}
        has_fixed_slot = row["dayOfWeek"] != NO_FIXED_DAY
        item = items.setdefault(
            f"class:{row['semesterYearCode']}:{code}:{group}",
            {
                "course_code": code,
                "course_name": row["subject"]["nameVi"].strip(),
                "group": group,
                "sessions": [],
            },
        )
        item["sessions"].append(
            {
                "weekday": row["dayOfWeek"] if has_fixed_slot else None,
                "start": parse_time(row["startTime"]) if has_fixed_slot else None,
                "end": parse_time(row["endTime"]) if has_fixed_slot else None,
                "room": room.get("code"),
                "campus": ((room.get("building") or {}).get("campus") or {}).get("code"),
                "calendar_year": row["calendarYear"],
                "first_week": row["weeksCalendarBegin"],
                "weeks": row["weekSeriesDisplay"],
            }
        )
    return sort_sessions(items)


def parse_exams(rows: list[dict[str, Any]]) -> dict[str, Any]:
    items: dict[str, Any] = {}
    for row in rows:
        code = row["MAMONHOC"]
        group = row["NHOMLOP"]
        kind = row["LOAITHI"]
        item = items.setdefault(
            f"exam:{row['MANAMHOCHOCKY']}:{code}:{group}:{kind}",
            {
                "course_code": code,
                "course_name": row["TENMONHOC"].strip(),
                "group": group,
                "kind": kind,
                "sessions": [],
            },
        )
        item["sessions"].append(
            {
                "date": row["NGAYTHI"] or None,
                "start": parse_time(row["GIOBD"]),
                "minutes": int(row["GIO_SOPHUT"]) if row["GIO_SOPHUT"] else None,
                "room": row["MAPHONG"] or None,
                "campus": row["MACOSO"] or None,
            }
        )
    return sort_sessions(items)


def parse_time(text: str | None) -> str | None:
    if not text:
        return None
    match = re.fullmatch(r"(\d{1,2})[gGhH:](\d{2})", text.strip())
    if match is None:
        raise ValueError("unknown time format")
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def sort_sessions(items: dict[str, Any]) -> dict[str, Any]:
    for item in items.values():
        item["sessions"].sort(key=lambda session: [str(value) for value in session.values()])
    return items
