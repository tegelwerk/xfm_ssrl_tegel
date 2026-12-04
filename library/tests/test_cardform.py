"""Organize cards take their fields and visual from card.yaml."""

from pathlib import Path

import pytest

from tegel.xfm.dataserver.zarrfile import load_zarr
from tegel.xfm.library.cardform import load_card

SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "raw.yaml"
CARD = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "card.yaml"


def test_card_uses_scan_fields_and_the_designated_array() -> None:
    card = load_card(CARD, SCHEMA)
    zarr = load_zarr(SCHEMA)
    assert card["title"] == "scan_name"
    assert [field["name"] for field in card["fields"]] == [
        "sample_code",
        "study",
        "energy_kev",
        "map_shape",
    ]
    assert card["visual"]["array"] == "total_counts"
    assert card["visual"]["part"] == zarr["designated_part"]
    assert card["visual"]["crop"] == {"height": 100, "width": 100}
    assert zarr["path"] == "scan.ome.zarr"
    names = [array["name"] for array in zarr["arrays"]]
    assert names == ["mca", "energy_ev", "scaler", "total_counts"]


def test_visual_must_name_an_assembled_array(tmp_path: Path) -> None:
    path = tmp_path / "card.yaml"
    path.write_text(
        "schema_id: https://w3id.org/tegel/xfm/raw\n"
        "title: scan_name\n"
        "fields: []\n"
        "visual:\n"
        "  array: missing\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="assembled array"):
        load_card(path, SCHEMA)


def test_a_card_can_omit_the_visual(tmp_path: Path) -> None:
    path = tmp_path / "card.yaml"
    path.write_text(
        "schema_id: https://w3id.org/tegel/xfm/raw\ntitle: scan_name\nfields: []\n",
        encoding="utf-8",
    )
    assert load_card(path, SCHEMA)["visual"] is None
