import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from filelock import Timeout
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from hcmut_whisperer.api.access import COOKIE_NAME, Access
from hcmut_whisperer.api.jobs import Jobs
from hcmut_whisperer.api.view import build_state
from hcmut_whisperer.app import autostart
from hcmut_whisperer.app.connect import (
    ConnectFailed,
    bridge_command,
    connect,
    disconnect,
    is_connected,
)
from hcmut_whisperer.core.check import next_manual_check
from hcmut_whisperer.core.models import HCMUT_TIMEZONE
from hcmut_whisperer.core.store import Store
from hcmut_whisperer.mcp_server.endpoint import McpEndpoint

HOST = "127.0.0.1"
PORT = 8765
APP_NAME = "hcmut-whisperer"
LOG_LINE_COUNT = 40
COOKIE_LIFETIME_SECONDS = 365 * 24 * 60 * 60
MCP_PATH = "/mcp"
AI_APPS = ("claude", "codex")
PUBLIC_API_PATHS = ("/api/health", "/api/open")
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def find_ui_dir() -> Path:
    package_dir = Path(__file__).resolve().parent.parent
    packaged_ui = package_dir / "static"
    return packaged_ui if packaged_ui.exists() else package_dir.parent.parent / "ui"


def do_nothing() -> None:
    pass


def create_app(
    store: Store,
    jobs: Jobs,
    access: Access,
    port: int = PORT,
    on_change: Callable[[], None] = do_nothing,
    send_test_notification: Callable[[], None] = do_nothing,
    quit_app: Callable[[], None] = do_nothing,
) -> Starlette:
    allowed_hosts = {f"{HOST}:{port}", f"localhost:{port}"}

    async def guard(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = check_request(request) or await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    def check_request(request: Request) -> Response | None:
        host = request.headers.get("host")
        if host not in allowed_hosts:
            return error("wrong_host", 403)
        if request.url.path == MCP_PATH:
            return check_mcp_request(request, f"http://{host}")
        if request.method == "POST" and request.headers.get("origin") != f"http://{host}":
            return error("wrong_origin", 403)
        path = request.url.path
        needs_cookie = path.startswith("/api/") and path not in PUBLIC_API_PATHS
        if needs_cookie and not access.is_valid_cookie(request.cookies.get(COOKIE_NAME)):
            return error("not_allowed", 401)
        return None

    def check_mcp_request(request: Request, own_origin: str) -> Response | None:
        # AI apps send no Origin. A web page always does.
        if request.headers.get("origin", own_origin) != own_origin:
            return error("wrong_origin", 403)
        if not access.is_valid_mcp_header(request.headers.get("authorization")):
            return error("not_allowed", 401)
        if request.method != "POST":
            return error("method_not_allowed", 405)
        return None if store.load_settings().mcp else error("mcp_off", 403)

    def health(_: Request) -> Response:
        return JSONResponse({"app": APP_NAME})

    def open_ui(request: Request) -> Response:
        response = RedirectResponse("/", status_code=303)
        if access.redeem_code(request.query_params.get("code", "")):
            response.set_cookie(
                COOKIE_NAME,
                access.cookie_value,
                max_age=COOKIE_LIFETIME_SECONDS,
                httponly=True,
                samesite="strict",
            )
        return response

    def state(_: Request) -> Response:
        now = datetime.now(HCMUT_TIMEZONE)
        next_check = next_manual_check(store, now)
        job = {
            "running": jobs.running,
            "last": jobs.last,
            "next_check": next_check.isoformat() if next_check else None,
        }
        return JSONResponse(
            {
                **build_state(store, now),
                "job": job,
                "settings": asdict(store.load_settings()),
                "autostart": autostart.is_enabled() if autostart.is_supported() else None,
                "connected": {app: is_connected(app) for app in AI_APPS},
                "mcp_command": shell_command(bridge_command()),
                "log": store.read_log(LOG_LINE_COUNT),
            }
        )

    def save_settings(body: dict[str, Any]) -> None:
        if "autostart" in body:
            autostart.enable() if body.pop("autostart") else autostart.disable()
        if body:
            store.save_settings(replace(store.load_settings(), **body))
        on_change()

    async def change_settings(request: Request) -> Response:
        try:
            body = await request.json()
        except ValueError:
            return error("bad_request", 400)
        if not are_valid_settings(body):
            return error("bad_request", 400)
        await run_in_threadpool(save_settings, body)
        return JSONResponse({})

    def connect_and_enable(app: str) -> None:
        connect(app)
        store.save_settings(replace(store.load_settings(), mcp=True))
        on_change()

    def edit_ai_app(edit: Callable[[str], None]) -> Any:
        async def handler(request: Request) -> Response:
            try:
                app = (await request.json())["app"]
            except (KeyError, TypeError, ValueError):
                return error("bad_request", 400)
            if app not in AI_APPS:
                return error("bad_request", 400)
            try:
                await run_in_threadpool(edit, app)
            except ConnectFailed as failure:
                return error(failure.reason, 422)
            return JSONResponse({})

        return handler

    def run_action(action: Callable[[], None]) -> Any:
        def handler(_: Request) -> Response:
            action()
            return JSONResponse({})

        return handler

    def start_job(kind: str) -> Any:
        def handler(_: Request) -> Response:
            if kind == "check" and next_manual_check(store, datetime.now(HCMUT_TIMEZONE)):
                return error("too_soon", 429)
            return JSONResponse({}, 202) if jobs.start(kind) else error("busy", 409)

        return handler

    def change_account(action: str) -> Any:
        def handler(_: Request) -> Response:
            if jobs.running:
                return error("busy", 409)
            try:
                with store.lock:
                    store.wipe() if action == "wipe" else store.clear_session()
            except Timeout:
                return error("busy", 409)
            on_change()
            return JSONResponse({})

        return handler

    async def mark_read(request: Request) -> Response:
        try:
            body = await request.json()
            update_ids = {str(update_id) for update_id in body["ids"]}
            read = bool(body["read"])
        except (KeyError, TypeError, ValueError):
            return error("bad_request", 400)
        await run_in_threadpool(store.mark_updates, update_ids, read)
        on_change()
        return JSONResponse({})

    def save_submitted(assignment_id: str, submitted: bool) -> bool:
        assignments = store.load_snapshot().get("lms", {}).get("data", {}).get("assignments", {})
        if assignment_id not in assignments:
            return False
        store.mark_submitted(assignment_id, submitted)
        return True

    async def mark_submitted(request: Request) -> Response:
        try:
            body = await request.json()
            assignment_id = str(body["id"])
            submitted = bool(body["submitted"])
        except (KeyError, TypeError, ValueError):
            return error("bad_request", 400)
        if not await run_in_threadpool(save_submitted, assignment_id, submitted):
            return error("not_found", 404)
        return JSONResponse({})

    return Starlette(
        routes=[
            Route("/api/health", health),
            Route("/api/open", open_ui),
            Route("/api/state", state),
            Route("/api/check", start_job("check"), methods=["POST"]),
            Route("/api/login", start_job("login"), methods=["POST"]),
            Route("/api/logout", change_account("logout"), methods=["POST"]),
            Route("/api/wipe", change_account("wipe"), methods=["POST"]),
            Route("/api/updates/read", mark_read, methods=["POST"]),
            Route("/api/assignments/submitted", mark_submitted, methods=["POST"]),
            Route("/api/settings", change_settings, methods=["POST"]),
            Route("/api/connect", edit_ai_app(connect_and_enable), methods=["POST"]),
            Route("/api/disconnect", edit_ai_app(disconnect), methods=["POST"]),
            Route("/api/notify-test", run_action(send_test_notification), methods=["POST"]),
            Route("/api/quit", run_action(quit_app), methods=["POST"]),
            Route(MCP_PATH, McpEndpoint(store, jobs, on_change)),
            Mount("/", StaticFiles(directory=find_ui_dir(), html=True)),
        ],
        middleware=[Middleware(BaseHTTPMiddleware, dispatch=guard)],
    )


def are_valid_settings(body: Any) -> bool:
    validators: dict[str, Callable[[Any], bool]] = {
        "check_time": lambda value: (
            isinstance(value, str)
            and re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", value) is not None
        ),
        "language": lambda value: value in ("vi", "en"),
        "notify": lambda value: isinstance(value, bool),
        "mcp": lambda value: isinstance(value, bool),
        "setup_done": lambda value: isinstance(value, bool),
        "autostart": lambda value: isinstance(value, bool) and autostart.is_supported(),
    }
    return isinstance(body, dict) and all(
        name in validators and validators[name](value) for name, value in body.items()
    )


def shell_command(command: list[str]) -> str:
    return subprocess.list2cmdline(command) if sys.platform == "win32" else shlex.join(command)


def error(reason: str, status_code: int) -> Response:
    return JSONResponse({"error": reason}, status_code)
