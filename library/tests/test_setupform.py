"""setup.yaml lists the servers the setup page shows."""

from pathlib import Path

from tegel.xfm.library.envfile import links_from_env, write_link
from tegel.xfm.library.setupform import load_setup_form

SETUP = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "setup.yaml"


def test_setup_form_lists_data_project_and_action() -> None:
    sections = {item["name"]: item for item in load_setup_form(SETUP)}
    assert list(sections) == ["source", "project", "action"]
    assert sections["source"]["title"] == "Data Server Setup"
    assert sections["source"]["connect"] is True
    assert sections["project"]["fields"][-1]["name"] == "records"
    assert sections["action"]["connect"] is False
    assert sections["action"]["title"] == "Action Server"


def test_project_records_stay_with_that_link(tmp_path: Path) -> None:
    path = tmp_path / ".tegel.env"
    token = tmp_path / "token"
    token.write_text("current-token\n", encoding="utf-8")
    write_link(path, "project", "http://127.0.0.1:8003", str(token), str(tmp_path / "crates"))
    write_link(path, "source", "http://127.0.0.1:8002", str(token))
    project = links_from_env(path)["project"]
    assert project["records"] == str(tmp_path / "crates")
    assert "records" not in links_from_env(path)["source"]
