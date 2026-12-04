"""A project document follows projects.yaml and can be searched and activated."""

from pathlib import Path

import pytest

from tegel.xfm.library.projects import ProjectStore, load_project_form

FORM = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "projects.yaml"


def test_project_form_shares_the_record_item_and_nests_it() -> None:
    form = load_project_form(FORM)
    project = form["hierarchy"]["project"]
    assert project["item"] == "record"
    assert [field["name"] for field in project["fields"]] == ["name", "description"]
    subprojects, people = project["contains"]
    assert subprojects["item"] == "record" and subprojects["nested"] is True
    assert people["item"] == "person" and people["nested"] is False
    assert subprojects["fields"] == form["items"]["record"]["fields"]
    assert [field["name"] for field in people["fields"]] == ["first", "last", "mi", "orcid"]


def test_hierarchy_rejects_an_unknown_item(tmp_path: Path) -> None:
    path = tmp_path / "projects.yaml"
    path.write_text(
        "items:\n"
        "  record:\n"
        "    label: Record\n"
        "    fields:\n"
        "      - {name: name, label: Name}\n"
        "hierarchy:\n"
        "  project:\n"
        "    item: missing\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown item 'missing'"):
        load_project_form(path)


def test_save_search_and_activate(tmp_path: Path) -> None:
    form = load_project_form(FORM)
    store = ProjectStore(tmp_path)
    store.remember_scheme(form)
    saved = store.save(
        form,
        {
            "name": "Radish maps",
            "description": "seed campaign",
            "subprojects": [
                {
                    "name": "seed A",
                    "description": "first batch",
                    "subprojects": [{"name": "batch 1", "description": "inner"}],
                },
                {"name": "", "description": "", "subprojects": []},
            ],
            "people": [{"first": "Ada", "last": "Lovelace", "mi": "B", "orcid": "0000-0001"}],
        },
    )
    assert saved["id"].startswith("prj_")
    assert saved["subprojects"] == [
        {
            "name": "seed A",
            "description": "first batch",
            "subprojects": [{"name": "batch 1", "description": "inner", "subprojects": []}],
        }
    ]
    assert store.search("batch")[0]["id"] == saved["id"]
    assert store.search("lovelace")[0]["id"] == saved["id"]
    assert store.search("missing") == []
    active = store.set_active(saved["id"], True)
    assert active["active"] is True
    assert [item["id"] for item in store.search(active=True)] == [saved["id"]]
    assert (tmp_path / "scheme.json").is_file()
