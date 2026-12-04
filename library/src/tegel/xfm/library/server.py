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
from tegel.xfm.library.pull import pull_crates, search_fields

HOST = "127.0.0.1"
LOCAL_PORT = 8003
CONTROL_PORT = 8004
SCHEMA = Path(__file__).resolve().parents[5] / "schemas" / "xfm" / "raw.yaml"
TOKEN_ENV = "TEGEL_SOURCE_TOKEN"


class SourceBody(BaseModel):
    url: str
    token: str


class PullBody(BaseModel):
    ids: list[str]


class Library:
    """Owns the source link, the records directory, and the local server process."""

    def __init__(self, output: Path, *, local_port: int = LOCAL_PORT) -> None:
        self.output = output
        self.records = output / "records"
        self.server_dir = output / "server"
        self.local_port = local_port
        self.records.mkdir(parents=True, exist_ok=True)
        self.server_dir.mkdir(parents=True, exist_ok=True)
        self.process: subprocess.Popen[bytes] | None = None
        self._source = _read_source(self.output / "source.json")

    @property
    def local_origin(self) -> str:
        return f"http://{HOST}:{self.local_port}"

    def close(self) -> None:
        self._stop()

    def save_source(self, url: str, token: str) -> None:
        origin = url.rstrip("/")
        self._source = {"url": origin, "token": token}
        path = self.output / "source.json"
        path.write_text(json.dumps(self._source), encoding="utf-8")
        path.chmod(0o600)
        _write_upstreams(self.output / "upstreams.yaml", origin)
        self.restart()

    def source_client(self) -> DataClient:
        if not self._source:
            raise HTTPException(status_code=409, detail="No source server is configured")
        return DataClient(self._source["url"], token=self._source["token"])

    def local_client(self) -> DataClient:
        token_path = self.server_dir / "token"
        if not token_path.is_file():
            raise HTTPException(status_code=503, detail="Local server has no token yet")
        token = token_path.read_text(encoding="utf-8").strip()
        return DataClient(self.local_origin, token=token)

    def restart(self) -> None:
        """Stop the local server and start it again so it restages ``records``."""
        self._stop()
        env = os.environ.copy()
        upstreams = self.output / "upstreams.yaml"
        if self._source and upstreams.is_file():
            env["TEGEL_UPSTREAMS"] = str(upstreams)
            env[TOKEN_ENV] = self._source["token"]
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

    @app.get("/source")
    def source() -> dict[str, Any]:
        found = library._source
        return {"url": found["url"] if found else "", "configured": bool(found)}

    @app.put("/source")
    def put_source(body: SourceBody) -> dict[str, str]:
        if not body.url.strip() or not body.token.strip():
            raise HTTPException(status_code=400, detail="url and token are required")
        library.save_source(body.url.strip(), body.token.strip())
        return {"url": library._source["url"]}  # type: ignore[index]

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
            "search": search_fields(SCHEMA, found.schema_id, list(found.search)),
            "properties": list(found.properties),
        }

    @app.get("/source/search")
    def search_source(request: Request) -> dict[str, Any]:
        filters = {
            key: value.strip()
            for key, value in request.query_params.items()
            if value.strip()
        }
        return _search(library.source_client(), filters)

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


def _read_source(path: Path) -> dict[str, str] | None:
    if not path.is_file():
        return None
    body = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(body, dict) or not body.get("url") or not body.get("token"):
        return None
    return {"url": str(body["url"]), "token": str(body["token"])}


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
