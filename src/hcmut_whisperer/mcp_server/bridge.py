"""Lets AI apps that only start local programs talk to the running app."""

import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, BinaryIO

import httpx

from hcmut_whisperer.api.access import Access
from hcmut_whisperer.api.server import MCP_PATH
from hcmut_whisperer.app import launcher
from hcmut_whisperer.core.store import Store
from hcmut_whisperer.messages import message

# Longer than hcmut_check_now waits.
REQUEST_TIMEOUT_SECONDS = 90
WORKER_COUNT = 4
PARSE_ERROR = -32700
SERVER_ERROR = -32000


def run_bridge(store: Store) -> int:
    if store.load_settings().mcp and launcher.find_running_app() == "none":
        launcher.launch_detached()
        launcher.wait_until_running()
    headers = {
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {Access(store.load_ui_key()).mcp_token}",
        "Content-Type": "application/json",
    }
    with httpx.Client(
        base_url=launcher.APP_URL, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS, trust_env=False
    ) as http:
        forward_lines(http, sys.stdin.buffer, sys.stdout.buffer)
    return 0


def forward_lines(http: httpx.Client, source: BinaryIO, target: BinaryIO) -> None:
    write_lock = threading.Lock()

    def forward(line: bytes) -> None:
        answer = ask_app(http, line)
        if answer:
            with write_lock:
                target.write(answer + b"\n")
                target.flush()

    # A slow check must not hold up the other questions.
    with ThreadPoolExecutor(WORKER_COUNT) as workers:
        for line in source:
            if line.strip():
                workers.submit(forward, line)


def ask_app(http: httpx.Client, line: bytes) -> bytes | None:
    try:
        request = json.loads(line)
    except ValueError:
        return error_answer(None, PARSE_ERROR, "Invalid JSON")
    try:
        response = http.post(MCP_PATH, content=line)
    except httpx.ConnectError:
        problem = message("mcp.not_running")
    except httpx.HTTPError:
        problem = message("mcp.no_answer")
    else:
        if response.is_success:
            return response.content or None
        is_off = response.status_code == 403
        problem = message("mcp.off" if is_off else "mcp.no_answer")
    expects_answer = isinstance(request, dict) and "method" in request and "id" in request
    return error_answer(request["id"], SERVER_ERROR, problem) if expects_answer else None


def error_answer(request_id: Any, code: int, text: str) -> bytes:
    error = {"code": code, "message": text}
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "error": error}).encode()
