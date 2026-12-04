"""Element lines come from the file inspect.yaml names."""

from pathlib import Path

import pytest

from tegel.xfm.library.inspectform import check_review, load_inspect

SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "raw.yaml"
INSPECT = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "inspect.yaml"


def test_inspect_lists_smak_lines_in_kev() -> None:
    form = load_inspect(INSPECT, SCHEMA)
    assert form["energy_units"] == "keV"
    assert form["precrop"] == {"top": 0, "left": 1, "bottom": 0, "right": 0}
    assert form["tags"] == []
    quality = next(item for item in form["review"] if item["name"] == "quality")
    actions = next(item for item in form["review"] if item["name"] == "actions")
    assert quality["choice"] == "one"
    assert [item["name"] for item in quality["options"]] == ["weak", "strong", "corrupted"]
    assert actions["choice"] == "many"
    assert [item["name"] for item in actions["options"]] == ["smak-ready", "package"]
    assert form["classes"] == [
        {"name": "background", "label": "Background", "value": 0},
        {"name": "foreground", "label": "Foreground", "value": 1},
    ]
    assert form["rejected"] == []
    labels = [item["label"] for item in form["elements"]]
    assert labels[0] == "S Kα"
    assert "Fe Kα" in labels
    assert labels[-1] == "Ba Lα"
    iron = next(item for item in form["elements"] if item["label"] == "Fe Kα")
    assert iron["energy"] == 6.4039
    assert iron["edge"] == 7.1120
    assert iron["edge_label"] == "Fe K-edge"


def test_a_bad_entry_is_reported_and_the_rest_remain(tmp_path: Path) -> None:
    (tmp_path / "lines.yaml").write_text(
        "energy_units: keV\n"
        "elements:\n"
        "  - {label: 'Fe Kα', energy: 6.4039, edge: 7.112, edge_label: 'Fe K-edge'}\n"
        "  - {label: 'Nope', energy: -1}\n"
        "  - energy: 3\n",
        encoding="utf-8",
    )
    path = tmp_path / "inspect.yaml"
    path.write_text(
        "schema_id: https://w3id.org/tegel/xfm/raw\n"
        "energies: lines.yaml\n"
        "tags:\n"
        "  - {name: standard, description: Usual setup}\n"
        "  - {name: standard, description: again}\n"
        "  - description: missing name\n",
        encoding="utf-8",
    )
    form = load_inspect(path, SCHEMA)
    assert [item["label"] for item in form["elements"]] == ["Fe Kα"]
    assert form["tags"] == [{"name": "standard", "description": "Usual setup"}]
    assert [item["reason"] for item in form["rejected"]] == [
        "Nope needs a positive energy",
        "an element needs a label",
        "a tag name is repeated",
        "a tag needs a name",
    ]


def test_a_precrop_margin_must_be_a_whole_pixel(tmp_path: Path) -> None:
    (tmp_path / "lines.yaml").write_text("energy_units: keV\nelements: []\n", encoding="utf-8")
    path = tmp_path / "inspect.yaml"
    path.write_text(
        "schema_id: https://w3id.org/tegel/xfm/raw\n"
        "energies: lines.yaml\n"
        "precrop: {top: 0, left: -1, bottom: 0, right: 0}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="precrop left"):
        load_inspect(path, SCHEMA)


def test_a_review_keeps_one_quality_and_any_actions() -> None:
    form = load_inspect(INSPECT, SCHEMA)
    saved = check_review(
        form, {"quality": ["strong"], "actions": ["package", "smak-ready"]}, "  seed  ",
    )
    assert saved == {
        "sections": {"quality": ["strong"], "actions": ["package", "smak-ready"]},
        "note": "seed",
    }
    with pytest.raises(ValueError, match="one choice"):
        check_review(form, {"quality": ["weak", "strong"]}, "")


def test_the_energies_file_must_sit_beside_inspect(tmp_path: Path) -> None:
    path = tmp_path / "inspect.yaml"
    path.write_text(
        "schema_id: https://w3id.org/tegel/xfm/raw\nenergies: ../lines.yaml\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="next to inspect.yaml"):
        load_inspect(path, SCHEMA)
