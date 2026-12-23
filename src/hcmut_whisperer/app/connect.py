"""Adds the MCP server to the config file of an AI app, or removes it."""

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


def config_path(app: str) -> Path:
    path = claude_config_path() if app == "claude" else codex_config_path()
    if not path.parent.is_dir():
        raise ConnectFailed("app_missing")
    return path.resolve()


def connect(app: str) -> None:
    update_config(config_path(app), add_to_claude if app == "claude" else add_to_codex)


def disconnect(app: str) -> None:
    update_config(config_path(app), remove_from_claude if app == "claude" else remove_from_codex)


def is_connected(app: str) -> bool:
    try:
        text = config_path(app).read_text(encoding="utf-8-sig")
        if app == "claude":
            return SERVER_NAME in json.loads(text)["mcpServers"]
        return SERVER_NAME in tomllib.loads(text)["mcp_servers"]
    except (ConnectFailed, KeyError, OSError, TypeError, ValueError):
        return False


def update_config(path: Path, edit: Callable[[str], str]) -> None:
    try:
        old_text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        new_text = edit(old_text)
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
    new_config = tomllib.loads(new_text)
    is_added = entry.items() <= new_config["mcp_servers"][SERVER_NAME].items()
    if not is_added or without_server(old_config) != without_server(new_config):
        raise ConnectFailed("bad_config")
    return new_text


def remove_from_claude(text: str) -> str:
    config = json.loads(text) if text.strip() else {}
    if SERVER_NAME not in config.get("mcpServers", {}):
        return text
    del config["mcpServers"][SERVER_NAME]
    return json.dumps(config, ensure_ascii=False, indent=2) + "\n"


def remove_from_codex(text: str) -> str:
    old_config = tomllib.loads(text)
    if SERVER_NAME not in old_config.get("mcp_servers", {}):
        return text
    new_text = remove_codex_table(text, with_subtables=True)
    new_config = tomllib.loads(new_text)
    is_removed = SERVER_NAME not in new_config.get("mcp_servers", {})
    if not is_removed or without_server(old_config) != without_server(new_config):
        raise ConnectFailed("bad_config")
    return new_text


def remove_codex_table(text: str, with_subtables: bool = False) -> str:
    subtable_prefixes = tuple(header.removesuffix("]") + "." for header in CODEX_HEADERS)
    kept_lines = []
    is_our_table = False
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("["):
            header = line.partition("#")[0].strip()
            is_our_table = header in CODEX_HEADERS or (
                with_subtables and header.startswith(subtable_prefixes)
            )
        if not is_our_table:
            kept_lines.append(line)
    return "".join(kept_lines)


def without_server(config: dict[str, Any]) -> dict[str, Any]:
    others = {name: value for name, value in config.items() if name != "mcp_servers"}
    servers = {
        name: value for name, value in config.get("mcp_servers", {}).items() if name != SERVER_NAME
    }
    return {**others, "mcp_servers": servers}
