"""A pulled crate is claimed metadata plus proxy array URLs."""

import json
from pathlib import Path

from tegel.core.contracts.resources import Resource, StructureFamily
from tegel.xfm.dataserver import RawScanReader
from tegel.xfm.library.pull import search_fields, write_crate

SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "raw.yaml"


def test_write_crate_is_a_proxy_scan(tmp_path: Path) -> None:
    crate = write_crate(
        tmp_path,
        resource_id="xfm_01m7nb2a3ce5ty1cfq2zwhd9x7",
        name="leaf",
        aims_leaf={"experiment_runs": [{"experiment_code": "leaf"}]},
        parts=[
            {
                "name": "mca-0",
                "shape": [4, 2, 3],
                "data_type": "<f8",
                "designated": False,
                "asset_uri": "http://127.0.0.1:8002/api/v1/metadata/xfm_01m7nb2a3ce5ty1cfq2zwhd9x7/mca-0",
            }
        ],
    )
    resource = Resource(
        id=crate.name,
        uri="urn:x",
        type="xfm.raw_scan",
        type_version="1",
        payload_uri=(crate / "ro-crate-metadata.json").resolve().as_uri(),
    )
    parts = {part.name: part for part in RawScanReader().describe(resource).parts}
    assert parts["mca-0"].remote == "proxy"
    assert parts["mca-0"].family is StructureFamily.array
    crate_json = json.loads((crate / "ro-crate-metadata.json").read_text(encoding="utf-8"))
    assert crate_json["@graph"][1]["identifier"] == crate.name


def test_search_labels_come_from_the_xfm_schema() -> None:
    fields = search_fields(SCHEMA, "https://w3id.org/tegel/xfm/raw", ["energy_kev", "study"])
    assert fields[0]["name"] == "energy_kev"
    assert "keV" in fields[0]["label"]
    assert fields[1]["name"] == "study"
    assert fields[1]["label"].startswith("campaign")
