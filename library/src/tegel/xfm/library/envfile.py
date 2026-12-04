"""Named server links in ``~/.tegel.env``.

Each name is a pair of keys, so more than the data server can be recorded::

    source.url=http://127.0.0.1:8002
    source.token_file=/path/to/token
    project.records=/path/to/crates

The token itself stays in the file the server rewrites. ``source`` is the
catalog this library searches. Other names are stored for later.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

SOURCE = "source"
PROJECT = "project"
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
_LEGACY = ("TEGEL_SOURCE_URL", "TEGEL_SOURCE_TOKEN")


def env_path() -> Path:
    return Path.home() / ".tegel.env"


def read_env(path: Path) -> dict[str, str]:
    """KEY=VALUE pairs. Blank lines and ``#`` comments are ignored."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :]
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[key.strip()] = value
    return values


def links_from_env(path: Path) -> dict[str, dict[str, str]]:
    """Named links that have both a server URL and a token file."""
    values = read_env(path)
    names = {
        key.rsplit(".", 1)[0]
        for key in values
        if key.endswith(".url") or key.endswith(".token_file")
    }
    found: dict[str, dict[str, str]] = {}
    for name in sorted(names):
        url = values.get(f"{name}.url", "").strip()
        token_file = values.get(f"{name}.token_file", "").strip()
        if url and token_file:
            link = {"name": name, "url": url, "token_file": token_file}
            records = values.get(f"{name}.records", "").strip()
            if records:
                link["records"] = records
            found[name] = link
    return found


def source_link(path: Path) -> dict[str, str] | None:
    return links_from_env(path).get(SOURCE)


def write_link(
    path: Path, name: str, url: str, token_file: str, records: str | None = None
) -> None:
    """Record one named link. Other names, and unrelated keys, stay put."""
    if not _NAME.fullmatch(name):
        raise ValueError(f"invalid link name {name!r}")
    values = read_env(path)
    for key in _LEGACY:
        values.pop(key, None)
    values[f"{name}.url"] = url
    values[f"{name}.token_file"] = token_file
    if records is not None:
        values[f"{name}.records"] = records
    lines = [f"{key}={value}" for key, value in values.items()]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def read_token(token_file: str) -> str:
    """The current bearer token. The server may rewrite this file on restart."""
    path = Path(token_file).expanduser()
    if not path.is_file():
        raise ValueError(f"Token file not found: {path}")
    token = path.read_text(encoding="utf-8").strip()
    if not token:
        raise ValueError(f"Token file is empty: {path}")
    return token
