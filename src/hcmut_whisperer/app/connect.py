"""Adds the MCP server to the config file of an AI app."""

import json
import os
import shutil
import sys
import tomllib
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from hcmut_whisperer.core.store import write_atomically

SERVER_NAME = "hcmut-please"
CODEX_HEADERS = (f"[mcp_servers.{SERVER_NAME}]", f'[mcp_servers."{SERVER_NAME}"]')


class ConnectFailed(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def bridge_command() -> list[str]:
    """The full path of this environment, because AI apps do not see the user's PATH."""
    python = Path(sys.executable)
    if sys.platform == "win32":
        # The app itself runs without a console, but the bridge needs one for stdin and stdout.
        python = python.with_name("python.exe")
    return [str(python), "-m", "hcmut_whisperer.cli", "mcp", "--stdio"]


def claude_config_path() -> Path:
    if sys.platform == "darwin":
        config_dir = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        config_dir = Path(os.environ["APPDATA"])
    else:
        config_dir = Path.home() / ".config"
    return config_dir / "Claude" / "claude_desktop_config.json"


def codex_config_path() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"


def connect(app: str) -> None:
    path, add_server = {
        "claude": (claude_config_path(), add_to_claude),
        "codex": (codex_config_path(), add_to_codex),
    }[app]
    if not path.parent.is_dir():
        raise ConnectFailed("app_missing")
    update_config(path.resolve(), add_server)


def update_config(path: Path, add_server: Callable[[str], str]) -> None:
    try:
        old_text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        new_text = add_server(old_text)
    except (AttributeError, ValueError) as error:
        raise ConnectFailed("bad_config") from error
    if new_text == old_text:
        return
    if path.exists():
        backup_name = f"{path.name}.backup-{datetime.now():%Y%m%d-%H%M%S}"
        shutil.copy2(path, path.with_name(backup_name))
    write_atomically(path, new_text.encode())


def add_to_claude(text: str) -> str:
    config = json.loads(text) if text.strip() else {}
    if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
        raise ConnectFailed("bad_config")
    command, *arguments = bridge_command()
    entry = {"command": command, "args": arguments}
    servers = config.setdefault("mcpServers", {})
    if servers.get(SERVER_NAME) == entry:
        return text
    servers[SERVER_NAME] = entry
    return json.dumps(config, ensure_ascii=False, indent=2) + "\n"


def add_to_codex(text: str) -> str:
    """Edits the text instead of rewriting the file, so the user's comments stay."""
    old_config = tomllib.loads(text)
    command, *arguments = bridge_command()
    entry = {"command": command, "args": arguments}
    old_entry = old_config.get("mcp_servers", {}).get(SERVER_NAME, {})
    if entry.items() <= old_entry.items():
        return text
    other_text = remove_codex_table(text).rstrip()
    # JSON strings and arrays of strings are valid TOML.
    table = "\n".join(
        [
            f"[mcp_servers.{SERVER_NAME}]",
            f"command = {json.dumps(command, ensure_ascii=False)}",
            f"args = {json.dumps(arguments, ensure_ascii=False)}",
        ]
    )
    new_text = f"{other_text}\n\n{table}\n".lstrip()
    if not only_server_changed(old_config, tomllib.loads(new_text), entry):
        raise ConnectFailed("bad_config")
    return new_text


def remove_codex_table(text: str) -> str:
    kept_lines = []
    is_our_table = False
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("["):
            is_our_table = line.partition("#")[0].strip() in CODEX_HEADERS
        if not is_our_table:
            kept_lines.append(line)
    return "".join(kept_lines)


def only_server_changed(old: dict[str, Any], new: dict[str, Any], entry: dict[str, Any]) -> bool:
    old_servers = dict(old.pop("mcp_servers", {}))
    new_servers = dict(new.pop("mcp_servers"))
    old_servers.pop(SERVER_NAME, None)
    new_entry = new_servers.pop(SERVER_NAME)
    return old == new and old_servers == new_servers and entry.items() <= new_entry.items()
