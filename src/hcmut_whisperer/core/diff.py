from typing import Any

from hcmut_whisperer.core.models import Change, SourceError

ASSIGNMENT_KINDS = ("assign", "quiz")


def diff_schedule(change_type: str, old: dict[str, Any], new: dict[str, Any]) -> list[Change]:
    if old["semester"] != new["semester"]:
        return []
    old_items = old["items"]
    new_items = new["items"]
    if old_items and not new_items:
        raise SourceError("empty_response")

    changes = []
    for item_id in [*new_items, *(item_id for item_id in old_items if item_id not in new_items)]:
        old_item = old_items.get(item_id)
        new_item = new_items.get(item_id)
        before = old_item["sessions"] if old_item else None
        after = new_item["sessions"] if new_item else None
        if before == after:
            continue
        item = new_item or old_item
        changes.append(
            Change(
                type=change_type,
                item_id=item_id,
                course_code=item["course_code"],
                course_name=item["course_name"],
                title=item["group"],
                before=before,
                after=after,
            )
        )
    return changes


def diff_exams(old: dict[str, Any], new: dict[str, Any]) -> list[Change]:
    return diff_schedule("exam_changed", old, new)


def diff_classes(old: dict[str, Any], new: dict[str, Any]) -> list[Change]:
    return diff_schedule("class_changed", old, new)


def diff_lms(old: dict[str, Any], new: dict[str, Any]) -> list[Change]:
    if old["courses"] and not new["courses"]:
        raise SourceError("empty_response")

    changes = []
    for course_id, new_course in new["courses"].items():
        old_course = old["courses"].get(course_id)
        if old_course is not None:
            changes += diff_modules(old_course, new_course)
            changes += diff_forums(old_course, new_course)

    for deadline_id, deadline in new["deadlines"].items():
        if deadline_id not in old["deadlines"]:
            changes.append(
                Change(
                    type="deadline_soon",
                    item_id=f"deadline:{deadline_id}",
                    course_code=deadline["course_code"],
                    course_name=deadline["course_name"],
                    title=deadline["title"],
                    before=None,
                    after={"due": deadline["due"]},
                    url=deadline["url"],
                )
            )
    return changes


def diff_modules(old_course: dict[str, Any], new_course: dict[str, Any]) -> list[Change]:
    changes = []

    def add(change_type: str, module_id: str, files: dict[str, int]) -> None:
        module = new_course["modules"][module_id]
        changes.append(
            Change(
                type=change_type,
                item_id=f"module:{module_id}",
                course_code=new_course["course_code"],
                course_name=new_course["course_name"],
                title=module["title"],
                before=None,
                after={"files": files},
                url=module["url"],
            )
        )

    for module_id, new_module in new_course["modules"].items():
        old_module = old_course["modules"].get(module_id)
        new_files = new_module["files"]
        if old_module is None:
            is_assignment = new_module["kind"] in ASSIGNMENT_KINDS
            add("new_assignment" if is_assignment else "new_material", module_id, new_files)
            continue
        old_files = old_module["files"]
        added = {name: modified for name, modified in new_files.items() if name not in old_files}
        updated = {
            name: modified
            for name, modified in new_files.items()
            if name in old_files and modified > old_files[name]
        }
        if added:
            add("new_material", module_id, added)
        if updated:
            add("file_updated", module_id, updated)
    return changes


def diff_forums(old_course: dict[str, Any], new_course: dict[str, Any]) -> list[Change]:
    changes = []
    for forum_id, new_discussions in new_course["forums"].items():
        old_discussions = old_course["forums"].get(forum_id)
        if old_discussions is None and forum_id in old_course["modules"]:
            continue
        for discussion_id, discussion in new_discussions.items():
            old_discussion = (old_discussions or {}).get(discussion_id)
            if old_discussion and discussion["modified"] <= old_discussion["modified"]:
                continue
            changes.append(
                Change(
                    type="announcement",
                    item_id=f"discussion:{discussion_id}",
                    course_code=new_course["course_code"],
                    course_name=new_course["course_name"],
                    title=discussion["title"],
                    before={"modified": old_discussion["modified"]} if old_discussion else None,
                    after={"modified": discussion["modified"]},
                    url=discussion["url"],
                )
            )
    return changes


def merge_lms(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Keep items the LMS stopped listing, so they are not reported as new when they return."""
    courses = dict(old["courses"])
    for course_id, new_course in new["courses"].items():
        old_course = courses.get(course_id, {"modules": {}, "forums": {}})
        forums = dict(old_course["forums"])
        for forum_id, discussions in new_course["forums"].items():
            forums[forum_id] = {**forums.get(forum_id, {}), **discussions}
        courses[course_id] = {
            **new_course,
            "modules": {**old_course["modules"], **new_course["modules"]},
            "forums": forums,
        }
    return {**new, "courses": courses, "deadlines": {**old["deadlines"], **new["deadlines"]}}
