import argparse
import sys
from dataclasses import replace
from datetime import datetime
from typing import Any

from filelock import Timeout

from hcmut_whisperer.core.auth import SignInError, sign_in
from hcmut_whisperer.core.check import CheckedTooRecently, CheckResult, NotSignedIn, check_now
from hcmut_whisperer.core.models import HCMUT_TIMEZONE, Update
from hcmut_whisperer.core.store import Store
from hcmut_whisperer.messages import message

LOGIN_LOCK_TIMEOUT_SECONDS = 120


def login(store: Store) -> int:
    print(message("login.start"))
    try:
        session = sign_in()
    except SignInError as error:
        print(message("login.failed", reason=message(f"reason.{error.reason}")))
        return 1
    with store.lock.acquire(timeout=LOGIN_LOCK_TIMEOUT_SECONDS):
        store.start_session(session)
    print(message("login.done"))
    return 0


def logout(store: Store) -> int:
    with store.lock:
        store.clear_session()
    print(message("logout.done"))
    return 0


def check(store: Store) -> int:
    try:
        result = check_now(store, datetime.now(HCMUT_TIMEZONE), use_cache=False)
    except NotSignedIn:
        print(message("login.required"))
        return 1
    except CheckedTooRecently:
        print(message("check.too_soon"))
        return 1
    print("\n".join(describe_result(result)))
    return 1 if result.failures else 0


def describe_result(result: CheckResult) -> list[str]:
    lines = []
    if result.updates:
        lines.append(message("check.updates", count=len(result.updates)))
        for update in result.updates:
            lines += describe_update(update)
    if result.baselines:
        lines.append(message("check.baseline", sources=source_names(result.baselines)))
    for source, error in result.failures.items():
        reason = message(f"reason.{error.reason}", detail=error.detail)
        lines.append(message("check.failed", source=message(f"source.{source}"), reason=reason))
    return lines or [message("check.no_updates")]


def source_names(sources: list[str]) -> str:
    return ", ".join(message(f"source.{source}") for source in sources)


def describe_update(update: Update) -> list[str]:
    course = f"{update.course_name} ({update.course_code})"
    lines = [f"- [{message(f'type.{update.type}')}] {course}: {update.title}"]
    if update.type in ("exam_changed", "class_changed"):
        describe = describe_exam if update.type == "exam_changed" else describe_class
        lines.append(f"    {describe_sessions(update.before, describe)}")
        lines.append(f"    → {describe_sessions(update.after, describe)}")
    elif update.type == "deadline_soon":
        due = datetime.fromisoformat(update.after["due"]).strftime("%H:%M %d %b %Y")
        lines.append(f"    {message('update.due', due=due)}")
    else:
        lines += [f"    {name.lstrip('/')}" for name in update.after.get("files", {})]
    if update.url:
        lines.append(f"    {update.url}")
    return lines


def describe_sessions(sessions: list[dict[str, Any]] | None, describe: Any) -> str:
    if not sessions:
        return message("update.none")
    return "; ".join(describe(session) for session in sessions)


def describe_exam(session: dict[str, Any]) -> str:
    unknown = message("unknown")
    date = session["date"]
    return message(
        "exam.session",
        date=datetime.fromisoformat(date).strftime("%d %b %Y") if date else unknown,
        start=session["start"] or unknown,
        minutes=session["minutes"] or unknown,
        room=session["room"] or unknown,
    )


def describe_class(session: dict[str, Any]) -> str:
    if session["weekday"] is None:
        return message("class.no_fixed_slot")
    unknown = message("unknown")
    return message(
        "class.session",
        weekday=message(f"weekday.{session['weekday']}"),
        start=session["start"] or unknown,
        end=session["end"] or unknown,
        room=session["room"] or unknown,
        weeks=session["weeks"],
    )


def start(store: Store) -> int:
    from hcmut_whisperer.app import launcher

    return launcher.start(store)


def run_in_foreground(store: Store) -> int:
    from hcmut_whisperer.app.background import run_background

    return run_background(store)


def stop(store: Store) -> int:
    from hcmut_whisperer.app import launcher

    return launcher.stop(store)


def change_autostart(action: str) -> int:
    from hcmut_whisperer.app import autostart

    if not autostart.is_supported():
        print(message("service.unsupported"))
        return 1
    if action == "install":
        autostart.enable()
        print(message("service.installed"))
    else:
        autostart.disable()
        print(message("service.uninstalled"))
    return 0


def connect(store: Store, app: str) -> int:
    from hcmut_whisperer.app.connect import SERVER_NAME, ConnectFailed
    from hcmut_whisperer.app.connect import connect as write_config

    app_name = {"claude": "Claude Desktop", "codex": "Codex"}[app]
    try:
        write_config(app)
    except ConnectFailed as failure:
        print(message(f"connect.{failure.reason}", app=app_name))
        return 1
    store.save_settings(replace(store.load_settings(), mcp=True))
    print(message("connect.done", name=SERVER_NAME, app=app_name))
    return 0


def run_mcp_bridge(store: Store) -> int:
    from hcmut_whisperer.mcp_server.bridge import run_bridge

    return run_bridge(store)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="hcmut")
    commands = parser.add_subparsers(dest="command", required=True)
    start_parser = commands.add_parser("start", help="start the app and open it in the browser")
    start_parser.add_argument(
        "--foreground", action="store_true", help="stay in this process, without opening a browser"
    )
    commands.add_parser("stop", help="stop the app")
    commands.add_parser("login", help="sign in to HCMUT")
    commands.add_parser("logout", help="delete the saved session")
    commands.add_parser("check", help="check now and print updates")
    service_parser = commands.add_parser("service", help="start the app when you log in")
    service_parser.add_argument("action", choices=["install", "uninstall"])
    mcp_parser = commands.add_parser("mcp", help="talk to an AI app, started by that app")
    mcp_parser.add_argument("--stdio", action="store_true", required=True)
    connect_parser = commands.add_parser("connect", help="add hcmut-please to an AI app")
    connect_parser.add_argument("app", choices=["claude", "codex"])
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    arguments = parse_arguments()
    try:
        if arguments.command == "service":
            return change_autostart(arguments.action)
        if arguments.command == "connect":
            return connect(Store(), arguments.app)
        if arguments.command == "start" and arguments.foreground:
            return run_in_foreground(Store())
        commands = {
            "start": start,
            "stop": stop,
            "login": login,
            "logout": logout,
            "check": check,
            "mcp": run_mcp_bridge,
        }
        return commands[arguments.command](Store())
    except Timeout:
        print(message("check.busy"))
    except KeyboardInterrupt:
        print()
    return 1


if __name__ == "__main__":
    sys.exit(main())
