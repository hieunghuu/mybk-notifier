import json
import os
import secrets
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import keyring
from cryptography.fernet import Fernet, InvalidToken
from filelock import FileLock

from hcmut_whisperer.core.models import Session, Update

DEFAULT_DATA_DIR = Path.home() / ".hcmut-whisperer"
KEYRING_SERVICE = "hcmut-whisperer"
KEYRING_USER = "session-key"


@dataclass(frozen=True)
class Settings:
    check_time: str = "07:00"
    notify: bool = True
    language: str = "vi"
    setup_done: bool = False
    mcp: bool = False


class Store:
    def __init__(self, data_dir: Path = DEFAULT_DATA_DIR) -> None:
        data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.data_dir = data_dir
        self.lock = FileLock(data_dir / ".lock", timeout=0)
        self.inbox_lock = FileLock(data_dir / ".inbox.lock", timeout=10)
        self.snapshot_path = data_dir / "snapshot.json"
        self.inbox_path = data_dir / "inbox.json"
        self.submitted_path = data_dir / "submitted.json"
        self.session_path = data_dir / "session.enc"
        self.status_path = data_dir / "status.json"
        self.ui_key_path = data_dir / "ui.key"
        self.settings_path = data_dir / "settings.json"
        self.log_path = data_dir / "logs" / "app.log"

    def load_snapshot(self) -> dict[str, Any]:
        return self._read_json(self.snapshot_path, {})

    def save_snapshot(self, snapshot: dict[str, Any]) -> None:
        self._write_json(self.snapshot_path, snapshot)

    def load_inbox(self) -> list[Update]:
        return [Update(**record) for record in self._read_json(self.inbox_path, [])]

    def add_to_inbox(self, updates: list[Update]) -> list[Update]:
        with self.inbox_lock:
            inbox = self.load_inbox()
            known_ids = {update.id for update in inbox}
            new_updates = [update for update in updates if update.id not in known_ids]
            if new_updates:
                self._save_inbox(inbox + new_updates)
        return new_updates

    def mark_updates(self, update_ids: set[str], read: bool) -> None:
        with self.inbox_lock:
            self._save_inbox(
                [
                    replace(update, read=read) if update.id in update_ids else update
                    for update in self.load_inbox()
                ]
            )

    def _save_inbox(self, updates: list[Update]) -> None:
        self._write_json(self.inbox_path, [asdict(update) for update in updates])

    def load_submitted(self) -> set[str]:
        """Assignments the student marked as submitted, such as when a teammate handed them in."""
        return set(self._read_json(self.submitted_path, []))

    def mark_submitted(self, assignment_id: str, submitted: bool) -> None:
        with self.inbox_lock:
            assignment_ids = self.load_submitted()
            if submitted:
                assignment_ids.add(assignment_id)
            else:
                assignment_ids.discard(assignment_id)
            self._write_json(self.submitted_path, sorted(assignment_ids))

    def load_settings(self) -> Settings:
        return Settings(**self._read_json(self.settings_path, {}))

    def save_settings(self, settings: Settings) -> None:
        self._write_json(self.settings_path, asdict(settings))

    def read_log(self, line_count: int) -> list[str]:
        if not self.log_path.exists():
            return []
        return self.log_path.read_text(encoding="utf-8").splitlines()[-line_count:]

    def load_status(self) -> dict[str, Any]:
        return self._read_json(self.status_path, {"student_code": None, "sources": {}})

    def save_source_status(self, source: str, now: datetime, failure: str | None) -> None:
        status = self.load_status()
        status["sources"][source] = {"checked_at": now.isoformat(), "failure": failure}
        self._write_json(self.status_path, status)

    def start_session(self, session: Session) -> None:
        """Save a new sign-in. Another student's schedule must not be compared with this one."""
        status = self.load_status()
        if status["student_code"] not in (None, session.student_code):
            self._delete_school_data()
        if self.load_session() is None:
            # Signing in from the setup page continues the setup. Renewing a session does not.
            self.save_settings(replace(self.load_settings(), setup_done=False))
        self.save_session(session)
        self._write_json(self.status_path, {"student_code": session.student_code, "sources": {}})

    def wipe(self) -> None:
        self.clear_session()
        self._delete_school_data()
        self.status_path.unlink(missing_ok=True)
        self.settings_path.unlink(missing_ok=True)
        if self.log_path.exists():
            self.log_path.write_text("", encoding="utf-8")

    def _delete_school_data(self) -> None:
        with self.inbox_lock:
            self.inbox_path.unlink(missing_ok=True)
            self.submitted_path.unlink(missing_ok=True)
        self.snapshot_path.unlink(missing_ok=True)

    def load_ui_key(self) -> bytes:
        if not self.ui_key_path.exists():
            write_atomically(self.ui_key_path, secrets.token_bytes(32))
        return self.ui_key_path.read_bytes()

    def load_session(self) -> Session | None:
        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
        if key is None or not self.session_path.exists():
            return None
        try:
            decrypted = Fernet(key).decrypt(self.session_path.read_bytes())
        except InvalidToken:
            return None
        return Session(**json.loads(decrypted))

    def save_session(self, session: Session) -> None:
        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
        if key is None:
            key = Fernet.generate_key().decode()
            keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key)
        encrypted = Fernet(key).encrypt(json.dumps(asdict(session)).encode())
        write_atomically(self.session_path, encrypted)

    def clear_session(self) -> None:
        self.session_path.unlink(missing_ok=True)
        if keyring.get_password(KEYRING_SERVICE, KEYRING_USER) is not None:
            keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)

    def _read_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_json(self, path: Path, value: Any) -> None:
        write_atomically(path, json.dumps(value, ensure_ascii=False, indent=2).encode())


def write_atomically(path: Path, content: bytes) -> None:
    descriptor, temporary_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-")
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        temporary_path.replace(path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
