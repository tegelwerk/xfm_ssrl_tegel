"""Named server links round-trip through a dotenv file."""

from pathlib import Path

import pytest

from tegel.xfm.library.envfile import links_from_env, read_token, source_link, write_link


def test_named_links_keep_other_keys_and_drop_a_raw_token(tmp_path: Path) -> None:
    path = tmp_path / ".tegel.env"
    path.write_text("OTHER=kept\nTEGEL_SOURCE_TOKEN=secret\n", encoding="utf-8")
    token = tmp_path / "token"
    token.write_text("current-token\n", encoding="utf-8")
    write_link(path, "source", "http://127.0.0.1:8002", str(token))
    write_link(path, "action", "http://127.0.0.1:8010", str(token))
    assert source_link(path) == {
        "name": "source",
        "url": "http://127.0.0.1:8002",
        "token_file": str(token),
    }
    assert set(links_from_env(path)) == {"source", "action"}
    text = path.read_text(encoding="utf-8")
    assert "OTHER=kept" in text
    assert "TEGEL_SOURCE_TOKEN" not in text
    assert "secret" not in text
    assert path.stat().st_mode & 0o777 == 0o600
    assert read_token(str(token)) == "current-token"


def test_missing_file_has_no_source(tmp_path: Path) -> None:
    assert source_link(tmp_path / ".tegel.env") is None


def test_link_name_must_be_a_key(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        write_link(tmp_path / ".tegel.env", "not a name", "http://127.0.0.1:8002", "token")
