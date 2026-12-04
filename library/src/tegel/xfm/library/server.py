"""Control API in front of a local ``tegel-xfm`` process.

The browser talks only to this process. The local Tegel server is a separate
process and is the Tiled catalog of pulled crates. Array reads are proxied to
it with its bearer token. The source token never leaves this process.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx
import uvicorn
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from tegel.core.client.data import DataClient, DataClientError
from tegel.xfm.library.envfile import (
    PROJECT,
    SOURCE,
    env_path,
    links_from_env,
    read_token,
    source_link,
    write_link,
)
from tegel.xfm.library.projects import ProjectStore, load_project_form
from tegel.xfm.library.pull import load_search_form, partition_search, pull_crates, within_ranges
from tegel.xfm.library.setupform import load_setup_form

HOST = "127.0.0.1"
LOCAL_PORT = 8003
CONTROL_PORT = 8004
SCHEMA = Path(__file__).resolve().parents[5] / "schemas" / "xfm" / "raw.yaml"
SEARCH = Path(__file__).resolve().parents[5] / "schemas" / "xfm" / "search.yaml"
SETUP = Path(__file__).resolve().parents[5] / "schemas" / "xfm" / "setup.yaml"
PROJECTS = Path(__file__).resolve().parents[5] / "schemas" / "xfm" / "projects.yaml"
TOKEN_ENV = "TEGEL_SOURCE_TOKEN"


class SourceBody(BaseModel):
    name: str = SOURCE
    url: str
    token_file: str
    records: str = ""


class PullBody(BaseModel):
    ids: list[str]


class ProjectBody(BaseModel):
    id: str = ""
    name: str = ""
    description: str = ""
    subprojects: list[dict[str, Any]] = []
    people: list[dict[str, str]] = []
    active: bool = False


class ActiveBody(BaseModel):
    active: bool


class Library:
    """Owns the source link, the records directory, and the local server process."""

    def __init__(
        self, output: Path, *, local_port: int = LOCAL_PORT, dotenv: Path | None = None
    ) -> None:
        self.output = output
        self.records = output / "records"
        self.server_dir = output / "server"
        self.local_port = local_port
        self.dotenv = dotenv or env_path()
        self.records.mkdir(parents=True, exist_ok=True)
        self.server_dir.mkdir(parents=True, exist_ok=True)
        self.projects = ProjectStore(self.server_dir / "projects")
        self.process: subprocess.Popen[bytes] | None = None
        self._source = source_link(self.dotenv)
        self._adopt_project()

    @property
    def local_origin(self) -> str:
        return f"http://{HOST}:{self.local_port}"

    def close(self) -> None:
        self._stop()

    def links(self) -> list[dict[str, str]]:
        return list(links_from_env(self.dotenv).values())

    def save_link(self, name: str, url: str, token_file: str, records: str = "") -> None:
        """Remember a named server from ``setup.yaml``.

        A section marked ``connect`` is probed before it is stored. ``source``
        is the catalog search uses. ``project`` is the local server whose
        directory holds the pulled RO-Crates. Other sections are stored only.
        """
        section = _section(name)
        origin = url.rstrip("/")
        token_text = token_file.strip()
        crate_dir = records.strip()
        if not origin or not token_text:
            raise HTTPException(status_code=400, detail="url and token_file are required")
        if _has_field(section, "records") and not crate_dir:
            raise HTTPException(status_code=400, detail="records is required")
        stored_token = token_text
        if section["connect"]:
            path = _token_path(token_text)
            try:
                token = read_token(str(path))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            _require_server(origin, token)
            stored_token = str(path)
        try:
            write_link(
                self.dotenv,
                name,
                origin,
                stored_token,
                crate_dir if _has_field(section, "records") else None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if name == SOURCE:
            self._source = {"name": SOURCE, "url": origin, "token_file": stored_token}
            record = self.output / "source.json"
            record.write_text(json.dumps(self._source), encoding="utf-8")
            record.chmod(0o600)
            _write_upstreams(self.output / "upstreams.yaml", origin)
            self.restart()
        elif name == PROJECT:
            self._use_project(origin, crate_dir)
            self.restart()

    def source_client(self) -> DataClient:
        if not self._source:
            raise HTTPException(status_code=409, detail="No source server is configured")
        try:
            token = read_token(self._source["token_file"])
        except ValueError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return DataClient(self._source["url"], token=token)

    def local_client(self) -> DataClient:
        link = links_from_env(self.dotenv).get(PROJECT)
        if link:
            try:
                token = read_token(link["token_file"])
            except ValueError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            return DataClient(link["url"].rstrip("/"), token=token)
        token_path = self.server_dir / "token"
        if not token_path.is_file():
            raise HTTPException(status_code=503, detail="Local server has no token yet")
        token = token_path.read_text(encoding="utf-8").strip()
        return DataClient(self.local_origin, token=token)

    def _adopt_project(self) -> None:
        link = links_from_env(self.dotenv).get(PROJECT)
        if link:
            self._use_project(link["url"], link.get("records", ""))

    def _use_project(self, origin: str, records: str) -> None:
        if records:
            path = Path(records).expanduser()
            path.mkdir(parents=True, exist_ok=True)
            self.records = path
        port = urlparse(origin).port
        if port:
            self.local_port = port

    def restart(self) -> None:
        """Stop the local server and start it again so it restages ``records``."""
        self._stop()
        env = os.environ.copy()
        upstreams = self.output / "upstreams.yaml"
        if self._source and upstreams.is_file():
            env["TEGEL_UPSTREAMS"] = str(upstreams)
            env[TOKEN_ENV] = read_token(self._source["token_file"])
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "tegel.xfm.actions",
                "--auth",
                "dev",
                "--records",
                str(self.records),
                "--output",
                str(self.server_dir),
                "--host",
                HOST,
                "--port",
                str(self.local_port),
            ],
            env=env,
        )
        self._wait_ready()

    def _stop(self) -> None:
        process = self.process
        self.process = None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    def _wait_ready(self) -> None:
        token_path = self.server_dir / "token"
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.process is not None and self.process.poll() is not None:
                raise HTTPException(status_code=502, detail="Local server exited during startup")
            if token_path.is_file():
                token = token_path.read_text(encoding="utf-8").strip()
                try:
                    response = httpx.get(
                        f"{self.local_origin}/capabilities",
                        headers={"Authorization": f"Bearer {token}"},
                        timeout=1,
                    )
                except httpx.HTTPError:
                    response = None
                if response is not None and response.status_code == 200:
                    return
            time.sleep(0.2)
        raise HTTPException(status_code=504, detail="Local server did not start")


def create_app(library: Library) -> FastAPI:
    """Setup and inspection routes. Array bytes come from the local server."""
    app = FastAPI(title="XFM library")
    app.state.library = library

    @app.get("/projects/form")
    def project_form() -> dict[str, Any]:
        try:
            form = load_project_form(PROJECTS)
        except ValueError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        library.projects.remember_scheme(form)
        return form

    @app.get("/projects")
    def project_list(q: str = "", active: bool | None = None) -> dict[str, Any]:
        found = library.projects.search(q, active=active)
        return {"count": len(found), "projects": found}

    @app.put("/projects")
    def put_project(body: ProjectBody) -> dict[str, Any]:
        try:
            form = load_project_form(PROJECTS)
            saved = library.projects.save(form, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        library.projects.remember_scheme(form)
        return saved

    @app.post("/projects/{project_id}/active")
    def project_active(project_id: str, body: ActiveBody) -> dict[str, Any]:
        try:
            return library.projects.set_active(project_id, body.active)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/setup")
    def setup() -> dict[str, Any]:
        return {"sections": _setup_sections(library)}

    @app.get("/source")
    def source() -> dict[str, Any]:
        found = library._source
        return {
            "configured": bool(found),
            "source": found,
            "links": library.links(),
        }

    @app.put("/source")
    def put_source(body: SourceBody) -> dict[str, str]:
        name = body.name.strip() or SOURCE
        if not body.url.strip() or not body.token_file.strip():
            raise HTTPException(status_code=400, detail="url and token_file are required")
        library.save_link(name, body.url.strip(), body.token_file.strip(), body.records.strip())
        return {"name": name}

    @app.get("/source/capabilities")
    def capabilities() -> dict[str, Any]:
        client = library.source_client()
        try:
            found = client.capabilities()
        except DataClientError as exc:
            raise HTTPException(status_code=exc.status_code or 502, detail=exc.message) from exc
        finally:
            client.close()
        return {
            "schema_id": found.schema_id,
            "search": load_search_form(SEARCH, SCHEMA),
            "properties": list(found.properties),
        }

    @app.get("/source/search")
    def search_source(request: Request) -> dict[str, Any]:
        try:
            exact, ranges = partition_search(
                load_search_form(SEARCH, SCHEMA), dict(request.query_params)
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        found = _search(library.source_client(), exact)
        found["hits"] = [
            hit for hit in found["hits"] if within_ranges(hit["properties"], ranges)
        ]
        found["count"] = len(found["hits"])
        return found

    @app.post("/library/pull")
    def pull(body: PullBody) -> dict[str, Any]:
        if not body.ids:
            raise HTTPException(status_code=400, detail="ids is required")
        client = library.source_client()
        try:
            written = pull_crates(library.records, client, body.ids)
        except DataClientError as exc:
            raise HTTPException(status_code=exc.status_code or 502, detail=exc.message) from exc
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        finally:
            client.close()
        library.restart()
        return {"pulled": written}

    @app.get("/local/catalog")
    def catalog() -> dict[str, Any]:
        return _search(library.local_client(), {})

    @app.get("/local/resources/{resource_id}")
    def resource(resource_id: str) -> dict[str, Any]:
        client = library.local_client()
        try:
            found = client.get(resource_id)
            descriptor = client.data(resource_id)
        except DataClientError as exc:
            raise HTTPException(status_code=exc.status_code or 502, detail=exc.message) from exc
        finally:
            client.close()
        return {
            "id": found.id,
            "name": found.name,
            "metadata": found.metadata,
            "parts": [
                {
                    "name": part.name,
                    "shape": part.shape,
                    "data_type": part.data_type,
                    "designated": part.designated,
                    "family": part.family.value,
                }
                for part in descriptor.parts
            ],
        }

    @app.get("/local/array/{resource_id}/{part}")
    def array(resource_id: str, part: str, slice: str | None = None) -> Response:
        client = library.local_client()
        try:
            payload = client.read_array(resource_id, part, slice)
        except DataClientError as exc:
            raise HTTPException(status_code=exc.status_code or 502, detail=exc.message) from exc
        finally:
            client.close()
        return Response(content=payload.data, media_type="application/octet-stream")

    return app


def main() -> None:
    """Listen for the dashboard and start the local Tegel server."""
    parser = argparse.ArgumentParser(prog="tegel-xfm-library")
    parser.add_argument("--output", type=Path, default=Path("library-run"))
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port", type=int, default=CONTROL_PORT)
    parser.add_argument("--local-port", type=int, default=LOCAL_PORT)
    args = parser.parse_args()
    library = Library(args.output.resolve(), local_port=args.local_port)
    library.restart()
    try:
        uvicorn.run(create_app(library), host=args.host, port=args.port)
    finally:
        library.close()


def _search(client: DataClient, filters: dict[str, str]) -> dict[str, Any]:
    try:
        result = client.search(filters)
    except DataClientError as exc:
        raise HTTPException(status_code=exc.status_code or 502, detail=exc.message) from exc
    finally:
        client.close()
    return {
        "count": result.count,
        "hits": [
            {
                "id": _resource_id(hit.uri),
                "name": hit.name,
                "properties": hit.properties,
            }
            for hit in result.hits
        ],
    }


def _resource_id(uri: str) -> str:
    return unquote(urlparse(uri).path.rstrip("/").rsplit("/", 1)[-1])


def _token_path(token_file: str) -> Path:
    path = Path(token_file).expanduser()
    if not path.is_file():
        raise HTTPException(status_code=400, detail=f"Token file not found: {path}")
    return path.resolve()


def _section(name: str) -> dict[str, Any]:
    try:
        sections = load_setup_form(SETUP)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    found = next((item for item in sections if item["name"] == name), None)
    if found is None:
        raise HTTPException(status_code=400, detail=f"Unknown server {name}")
    return found


def _has_field(section: dict[str, Any], field: str) -> bool:
    return any(item["name"] == field for item in section["fields"])


def _setup_sections(library: Library) -> list[dict[str, Any]]:
    try:
        sections = load_setup_form(SETUP)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    saved = {link["name"]: link for link in library.links()}
    running = {
        "url": library.local_origin,
        "token_file": str(library.server_dir / "token"),
        "records": str(library.records),
    }
    view: list[dict[str, Any]] = []
    for section in sections:
        link = saved.get(section["name"], {})
        fields = []
        for field in section["fields"]:
            value = str(link.get(field["name"], "")).strip() or field["default"]
            if not value and section["name"] == PROJECT:
                value = running.get(field["name"], "")
            fields.append(
                {
                    "name": field["name"],
                    "label": field["label"],
                    "value": value,
                    "wide": field["wide"],
                }
            )
        view.append(
            {
                "name": section["name"],
                "title": section["title"],
                "description": section["description"],
                "connect": section["connect"],
                "fields": fields,
            }
        )
    return view


def _require_server(origin: str, token: str) -> None:
    """Reject a token the server will not accept, before it is stored."""
    try:
        response = httpx.get(
            f"{origin}/capabilities",
            headers={"Authorization": f"Bearer {token}"},
            timeout=5,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Server did not respond") from exc
    if response.status_code == 401:
        raise HTTPException(status_code=401, detail="Token was rejected")
    if response.status_code != 200:
        raise HTTPException(
            status_code=response.status_code, detail="Server rejected the connection"
        )


def _write_upstreams(path: Path, origin: str) -> None:
    path.write_text(
        yaml.safe_dump(
            {
                "upstreams": [
                    {
                        "origin": origin,
                        "auth": "bearer",
                        "token_env": TOKEN_ENV,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
