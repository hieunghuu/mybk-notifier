"""The background process: web server, scheduler and tray icon."""

import logging
import socket
import sys
import threading
import webbrowser
from logging.handlers import RotatingFileHandler

import uvicorn

from hcmut_whisperer.api.access import Access
from hcmut_whisperer.api.jobs import JobOutcome, Jobs
from hcmut_whisperer.api.server import HOST, PORT, create_app
from hcmut_whisperer.app.launcher import create_ui_link
from hcmut_whisperer.app.notifications import compose_notification
from hcmut_whisperer.app.scheduler import Scheduler
from hcmut_whisperer.app.tray import Tray
from hcmut_whisperer.core.store import Store
from hcmut_whisperer.messages import message

logger = logging.getLogger(__name__)
LOG_SIZE_BYTES = 200_000


def run_background(store: Store) -> int:
    configure_logging(store)
    listener = claim_port()
    if listener is None:
        logger.warning("port %s is already in use, not starting", PORT)
        return 1

    access = Access(store.load_ui_key())
    jobs = Jobs(store)

    def quit_app() -> None:
        logger.info("quitting")
        scheduler.stop()
        server.should_exit = True
        tray.stop()

    def announce(outcome: JobOutcome) -> None:
        notification = compose_notification(outcome, store.load_settings())
        if notification:
            tray.notify(*notification)

    def send_test_notification() -> None:
        language = store.load_settings().language
        tray.notify(message("notify.test", language), message("notify.test_help", language))

    tray = Tray(store, jobs, lambda: webbrowser.open(create_ui_link(access)), quit_app)
    jobs.on_change = tray.refresh
    jobs.on_finish = announce
    scheduler = Scheduler(store, jobs, tray.refresh)
    app = create_app(
        store,
        jobs,
        access,
        on_change=tray.refresh,
        send_test_notification=send_test_notification,
        quit_app=quit_app,
    )
    config = uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=2)
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]})

    logger.info("started")
    server_thread.start()
    scheduler.start()
    try:
        tray.run()
    finally:
        scheduler.stop()
        server.should_exit = True
        server_thread.join(timeout=5)
    return 0


def claim_port() -> socket.socket | None:
    """Owning the port is what keeps the app to a single instance."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform != "win32":
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind((HOST, PORT))
    except OSError:
        listener.close()
        return None
    listener.listen()
    return listener


def configure_logging(store: Store) -> None:
    store.log_path.parent.mkdir(exist_ok=True)
    handler = RotatingFileHandler(
        store.log_path, maxBytes=LOG_SIZE_BYTES, backupCount=1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%d/%m %H:%M:%S"))
    logging.basicConfig(level=logging.WARNING, handlers=[handler])
    logging.getLogger("hcmut_whisperer").setLevel(logging.INFO)
