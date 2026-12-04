"""A scan keeps one subproject per project, and inactive projects stay hidden."""

import pytest

from tegel.xfm.library.assignments import AssignmentStore


def _project(project_id: str, name: str, *subprojects: str, active: bool = True) -> dict:
    return {
        "id": project_id,
        "name": name,
        "active": active,
        "subprojects": [{"name": item, "subprojects": []} for item in subprojects],
    }


def test_assign_replaces_the_subproject_inside_one_project(tmp_path) -> None:
    store = AssignmentStore(tmp_path / "assignments.json")
    seeds = _project("prj_seeds", "seeds", "A", "B")
    leafs = _project("prj_leafs", "Leafs", "A")
    store.assign(["scan-1", "scan-2"], seeds, ["A"])
    store.assign(["scan-1"], leafs, ["A"])
    store.assign(["scan-1"], seeds, ["B"])

    visible = store.visible([seeds, leafs])
    assert visible["scan-1"] == [
        {
            "project_id": "prj_leafs",
            "project": "Leafs",
            "path": ["A"],
            "subproject": "A",
        },
        {
            "project_id": "prj_seeds",
            "project": "seeds",
            "path": ["B"],
            "subproject": "B",
        },
    ]
    assert visible["scan-2"][0]["subproject"] == "A"
    assert len(visible["scan-1"]) == 2


def test_remove_drops_one_project_and_leaves_the_other(tmp_path) -> None:
    store = AssignmentStore(tmp_path / "assignments.json")
    seeds = _project("prj_seeds", "seeds", "A")
    leafs = _project("prj_leafs", "Leafs", "A")
    store.assign(["scan-1"], seeds, ["A"])
    store.assign(["scan-1"], leafs, ["A"])
    store.remove(["scan-1"], "prj_seeds")
    remaining = store.visible([seeds, leafs])["scan-1"]
    assert [place["project_id"] for place in remaining] == ["prj_leafs"]
    store.remove(["scan-1"], "prj_leafs")
    assert store.visible([seeds, leafs]) == {}


def test_inactive_projects_are_omitted(tmp_path) -> None:
    store = AssignmentStore(tmp_path / "assignments.json")
    seeds = _project("prj_seeds", "seeds", "A", active=False)
    store.assign(["scan-1"], seeds, ["A"])
    assert store.visible([seeds]) == {}


def test_unknown_subproject_is_rejected(tmp_path) -> None:
    store = AssignmentStore(tmp_path / "assignments.json")
    seeds = _project("prj_seeds", "seeds", "A")
    with pytest.raises(ValueError, match="unknown subproject"):
        store.assign(["scan-1"], seeds, ["missing"])
    assert store.visible([seeds]) == {}
