"""E05-REQ-01 … E05-REQ-03: attribute schema registry v0."""

from __future__ import annotations

import pytest
import yaml

from substituterank.constraints.product_rules import extract_product
from substituterank.constraints.query_rules import parse_query
from substituterank.constraints.schema import SCHEMA_PATH, SchemaError, load_registry
from tests.unit.constraints.conftest import CASES, tiny_products

pytestmark = pytest.mark.unit


def test_registry_loads_schema_v0():
    reg = load_registry()
    attrs = reg["attributes"]
    assert reg["schema_version"] == "v0"
    for name, unit in [("power_w", "W"), ("length_m", "m"), ("ram_gb", "GB"), ("storage_gb", "GB"),
                       ("capacity_l", "L"), ("voltage_v", "V"), ("price_usd", "USD")]:
        assert attrs[name] == {"type": "number", "unit": unit}
    assert attrs["connector"]["type"] == "enum_set"
    assert attrs["compatible_with"]["type"] == "entity_list"
    assert attrs["touchscreen"]["type"] == "boolean"


def test_registry_rejects_incomplete_attribute(tmp_path):
    data = yaml.safe_load(SCHEMA_PATH.read_text())
    del data["attributes"]["power_w"]["type"]
    path = tmp_path / "attributes.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(SchemaError, match="power_w"):
        load_registry(path)


def test_records_cite_schema_version():
    parsed = parse_query(CASES["queries"]["Q-LAPTOP"])
    rows = extract_product(tiny_products()["P001"])
    assert parsed["schema_version"] == "v0"
    assert rows and all(r["schema_version"] == "v0" for r in rows)


def test_unregistered_attribute_rejected():
    def stub(product):
        return [{"attribute": "wattage_kw", "value": 0.1, "unit": "kW", "raw_text": "100W",
                 "evidence_field": "title", "evidence_span": [0, 4]}]

    rows = None
    with pytest.raises(SchemaError, match="wattage_kw"):
        rows = extract_product(tiny_products()["P001"], extractor=stub)
    assert rows is None


def test_final_schema_is_new_version(tmp_path):
    """E05-REQ-60: a final schema registers as `v1` beside `v0`; new records cite v1, v0 items still load."""
    from substituterank.constraints.challenge import check_item
    from substituterank.constraints.schema import load_registry_version, schema_versions
    from tests.challenge_fixture import items

    v0 = yaml.safe_load(SCHEMA_PATH.read_text())
    (tmp_path / "attributes_v0.yaml").write_text(yaml.safe_dump(v0))
    v1 = {**v0, "schema_version": "v1", "attributes": {k: v for k, v in v0["attributes"].items() if k != "material"}}
    v1["attributes"]["weight_kg"] = {"type": "number", "unit": "kg"}
    (tmp_path / "attributes.yaml").write_text(yaml.safe_dump(v1))
    assert sorted(schema_versions(tmp_path)) == ["v0", "v1"]
    reg1 = load_registry_version("v1", tmp_path)
    assert parse_query(CASES["queries"]["Q-CABLE"], registry=reg1)["schema_version"] == "v1"
    assert {r["schema_version"] for r in extract_product(tiny_products()["P002"], registry=reg1)} == {"v1"}
    braided = next(it for it in items() if it["constraint_type"] == "categorical")  # `material` is v0 only
    check_item(braided, config_dir=tmp_path)
    braided["gold_constraints"]["schema_version"] = "v1"
    with pytest.raises(SchemaError, match="material"):
        check_item(braided, config_dir=tmp_path)
    with pytest.raises(SchemaError, match="v9"):
        load_registry_version("v9", tmp_path)
