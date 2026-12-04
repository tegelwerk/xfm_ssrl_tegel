"""A pulled crate is claimed metadata plus proxy array URLs."""

import json
from pathlib import Path

import yaml

from tegel.core.contracts.resources import Resource, StructureFamily
from tegel.xfm.dataserver import RawScanReader
from tegel.xfm.library.pull import (
    load_search_form,
    partition_search,
    search_fields,
    within_ranges,
    write_crate,
)

SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "raw.yaml"
SEARCH = Path(__file__).resolve().parents[2] / "schemas" / "xfm" / "search.yaml"
PROFILE = Path(__file__).resolve().parents[2] / "dataserver" / "schema" / "profile.yaml"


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
    graph = {item["@id"]: item for item in crate_json["@graph"]}
    assert graph["./"]["identifier"] == crate.name
    assert graph["./"]["mainEntity"]["@id"] == "scan.ome.zarr/"
    tiled = graph["scan.ome.zarr/0"]
    assert tiled["encodingFormat"] == "application/x-tiled"
    assert tiled["contentUrl"].endswith("/mca-0")


def test_search_labels_come_from_the_xfm_schema() -> None:
    fields = search_fields(SCHEMA, "https://w3id.org/tegel/xfm/raw", ["energy_kev", "study"])
    assert fields[0]["name"] == "energy_kev"
    assert "keV" in fields[0]["label"]
    assert fields[1]["name"] == "study"
    assert fields[1]["label"] == "sample campaign"


def test_search_form_matches_schema_and_profile() -> None:
    form = load_search_form(SEARCH, SCHEMA)
    schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    profile = yaml.safe_load(PROFILE.read_text(encoding="utf-8"))
    attributes = schema["classes"]["XfmRawScan"]["attributes"]
    assert "SsrlInstrument" in schema["classes"]
    assert schema["classes"]["SsrlInstrument"]["is_a"] == "Instrument"
    dated = next(item for item in form if item["name"] == "experiment_date")
    assert dated["type"] == "date-range"
    assert "date" in dated["label"]
    instrument = next(item for item in form if item["type"] == "instrument")
    subclass = instrument["subclasses"][0]
    assert subclass["name"] == "SSRL"
    assert subclass["facility"] == "SSRL"
    assert "BL2-3" in subclass["beamline"]
    for item in form:
        if item["type"] == "text":
            assert item["name"] in attributes
            assert item["name"] in profile["search"]
        elif item["type"] == "date-range":
            assert item["name"] in profile["properties"]
    assert "facility" in profile["search"] and "beamline" in profile["search"]


def test_instrument_filters_use_the_ssrl_subclass() -> None:
    form = load_search_form(SEARCH, SCHEMA)
    exact, ranges = partition_search(form, {"facility": "SSRL", "beamline": "BL14-3"})
    assert exact == {"facility": "SSRL", "beamline": "BL14-3"}
    assert ranges == []


def test_date_range_is_applied_after_exact_search() -> None:
    form = load_search_form(SEARCH, SCHEMA)
    exact, ranges = partition_search(
        form,
        {
            "study": "radGA",
            "experiment_date_from": "2023-08-01",
            "experiment_date_to": "2023-08-31",
        },
    )
    assert exact == {"study": "radGA"}
    hits = [
        {"properties": {"experiment_date": "2023-08-21"}},
        {"properties": {"experiment_date": "2024-01-01"}},
    ]
    kept = [hit for hit in hits if within_ranges(hit["properties"], ranges)]
    assert [hit["properties"]["experiment_date"] for hit in kept] == ["2023-08-21"]
