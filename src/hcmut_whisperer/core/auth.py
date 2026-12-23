import base64
import multiprocessing
import os
import re
import secrets
import shutil
import sys
import tempfile
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from http.cookiejar import Cookie
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlsplit

import httpx

from hcmut_whisperer.core.models import Session, SessionExpired, SourceError
from hcmut_whisperer.core.sources.lms import LMS_URL
from hcmut_whisperer.core.sources.mybk import CLASSES_PATH, EXAMS_PATH, MYBK_URL

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page, Request

SSO_HOST = "sso.hcmut.edu.vn"
MYBK_HOST = "mybk.hcmut.edu.vn"
LMS_HOST = "lms.hcmut.edu.vn"
MYBK_LOGIN_URL = f"{MYBK_URL}/app/login?type=cas"
MYBK_HOME_URL = f"{MYBK_URL}/app/"
MYBK_CLASSES_PAGE_URL = f"{MYBK_URL}/app/he-thong-quan-ly/sinh-vien/tkb"
MYBK_EXAMS_PAGE_URL = f"{MYBK_URL}/app/he-thong-quan-ly/sinh-vien/lich-thi"
LMS_LOGIN_URL = f"{LMS_URL}/login/index.php?authCAS=CAS"
LMS_LAUNCH_URL = f"{LMS_URL}/admin/tool/mobile/launch.php"

SIGN_IN_TIMEOUT_MS = 5 * 60 * 1000
PAGE_TIMEOUT_MS = 60 * 1000
MAX_REDIRECTS = 10
LAUNCH_REDIRECT = re.compile(r"moodlemobile://token=([A-Za-z0-9+/=]+)")


class SignInError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def find_browser() -> Path:
    if sys.platform == "darwin":
        candidates = [
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
            Path("/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"),
        ]
    elif sys.platform == "win32":
        install_roots = [
            Path(os.environ[name])
            for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
            if name in os.environ
        ]
        executables = [
            "Google/Chrome/Application/chrome.exe",
            "Microsoft/Edge/Application/msedge.exe",
            "BraveSoftware/Brave-Browser/Application/brave.exe",
        ]
        candidates = [root / executable for executable in executables for root in install_roots]
    else:
        commands = ["google-chrome", "microsoft-edge", "brave-browser", "chromium"]
        candidates = [Path(path) for path in map(shutil.which, commands) if path]

    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise SignInError("browser_missing")


def is_signed_in_to_mybk(url: str) -> bool:
    parts = urlsplit(url)
    return (
        parts.hostname == MYBK_HOST
        and parts.path.startswith("/app")
        and not parts.path.startswith("/app/login")
    )


def is_signed_in_to_lms(url: str) -> bool:
    parts = urlsplit(url)
    return parts.hostname == LMS_HOST and not parts.path.startswith("/login")


def decode_launch_token(encoded: str) -> str:
    parts = base64.b64decode(encoded).decode().split(":::")
    if len(parts) not in (2, 3) or not parts[1]:
        raise SignInError("lms_token_missing")
    return parts[1]


def read_page_token(html: str) -> str | None:
    for tag in re.findall(r"<input\b[^>]*>", html, re.IGNORECASE):
        if re.search(r"\b(?:id|name)=[\"']hid_Token[\"']", tag):
            value = re.search(r"\bvalue=[\"']([^\"']+)[\"']", tag)
            return value.group(1) if value else None
    return None


def sign_in(headless: bool = False) -> Session:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    browser_path = find_browser()
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile_dir,
        sync_playwright() as playwright,
        playwright.chromium.launch_persistent_context(
            profile_dir, executable_path=browser_path, headless=headless, no_viewport=True
        ) as context,
    ):
        page = context.pages[0]
        try:
            return _read_session(context, page)
        except PlaywrightTimeoutError as error:
            raise SignInError("timed_out") from error
        except PlaywrightError as error:
            if page.is_closed():
                raise SignInError("cancelled") from error
            raise SignInError("browser_failed") from error


def sign_in_in_child_process() -> Session:
    """Keep Playwright out of the long-running app, so its memory is freed after sign-in."""
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=1, mp_context=context) as executor:
        return executor.submit(sign_in).result()


def _read_session(context: "BrowserContext", page: "Page") -> Session:
    page.goto(MYBK_LOGIN_URL, wait_until="domcontentloaded")
    page.wait_for_url(
        is_signed_in_to_mybk, timeout=SIGN_IN_TIMEOUT_MS, wait_until="domcontentloaded"
    )
    classes_request = _capture_request(page, MYBK_CLASSES_PAGE_URL, CLASSES_PATH)
    exams_request = _capture_request(page, MYBK_EXAMS_PAGE_URL, EXAMS_PATH)
    lms_token = _read_lms_token(context, page)
    return Session(
        mybk_token=exams_request.all_headers()["authorization"],
        internal_id=parse_qs(urlsplit(classes_request.url).query)["studentId"][0],
        student_code=parse_qs(urlsplit(exams_request.url).query)["masv"][0],
        lms_token=lms_token,
        cookies=[
            {name: cookie[name] for name in ("name", "value", "domain", "path", "secure")}
            for cookie in context.cookies([f"https://{SSO_HOST}/cas/login", MYBK_HOME_URL])
        ],
    )


def _capture_request(page: "Page", page_url: str, api_path: str) -> "Request":
    with page.expect_request(
        lambda request: urlsplit(request.url).path == api_path, timeout=PAGE_TIMEOUT_MS
    ) as captured:
        page.goto(page_url, wait_until="domcontentloaded")
    return captured.value


def _read_lms_token(context: "BrowserContext", page: "Page") -> str:
    page.goto(LMS_LOGIN_URL, wait_until="domcontentloaded")
    page.wait_for_url(
        is_signed_in_to_lms, timeout=SIGN_IN_TIMEOUT_MS, wait_until="domcontentloaded"
    )
    response = context.request.get(
        LMS_LAUNCH_URL,
        params={
            "service": "moodle_mobile_app",
            "passport": secrets.token_hex(8),
            "urlscheme": "moodlemobile",
        },
        max_redirects=0,
    )
    match = LAUNCH_REDIRECT.search(response.headers.get("location", ""))
    if match is None:
        raise SignInError("lms_token_missing")
    return decode_launch_token(match.group(1))


def renew_mybk_session(session: Session, transport: httpx.BaseTransport | None = None) -> Session:
    with httpx.Client(timeout=30, transport=transport) as client:
        for cookie in session.cookies:
            client.cookies.jar.set_cookie(_to_jar_cookie(cookie))

        login_response = _get_over_https(client, MYBK_LOGIN_URL)
        if login_response.status_code == 403:
            raise SourceError("too_many_sign_ins")
        if login_response.url.host == SSO_HOST:
            raise SessionExpired("sso")

        home_response = _get_over_https(client, MYBK_HOME_URL)
        home_response.raise_for_status()
        token = read_page_token(home_response.text)
        if not is_signed_in_to_mybk(str(home_response.url)) or token is None:
            raise SessionExpired("mybk")
        return replace(session, mybk_token=token, cookies=_from_jar_cookies(client.cookies.jar))


def _get_over_https(client: httpx.Client, url: str) -> httpx.Response:
    # myBK redirects to plain http, which would expose the CAS ticket and session cookie.
    for _ in range(MAX_REDIRECTS):
        response = client.get(url)
        if response.next_request is None:
            return response
        url = str(response.next_request.url.copy_with(scheme="https"))
    raise SourceError("unexpected_response", "too many redirects")


def _to_jar_cookie(cookie: dict[str, Any]) -> Cookie:
    domain = cookie["domain"]
    return Cookie(
        version=0,
        name=cookie["name"],
        value=cookie["value"],
        port=None,
        port_specified=False,
        domain=domain,
        domain_specified=domain.startswith("."),
        domain_initial_dot=domain.startswith("."),
        path=cookie["path"],
        path_specified=True,
        secure=cookie["secure"],
        expires=None,
        discard=True,
        comment=None,
        comment_url=None,
        rest={},
    )


def _from_jar_cookies(jar: Iterable[Cookie]) -> list[dict[str, Any]]:
    return [
        {
            "name": cookie.name,
            "value": cookie.value,
            "domain": cookie.domain,
            "path": cookie.path,
            "secure": cookie.secure,
        }
        for cookie in jar
    ]
