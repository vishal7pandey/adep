"""DEXPI 1.3 / Proteus 4.1.1 export/import tests (ADE-14). Hermetic: no LLM, no network."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.dexpi import parse_dexpi_xml, serialize_to_dexpi_xml, split_isa_tag

EXTRACTION = {
    "header": {"drawing_number": "C02V03", "drawing_title": "Test P&ID"},
    "nodes": [
        {
            "id": "ProcessColumn-1",
            "tag": "K 2750",
            "type": "ProcessColumn",
            "nozzles": [{"id": "N1", "nominal_diameter": "DN 200"}],
        },
        {"id": "CentrifugalPump-1", "tag": "P-101A", "type": "CentrifugalPump"},
    ],
    "valves": [
        {
            "id": "OperatedValve-1",
            "tag": "FCV-104.01",
            "valve_type": "control",
            "actuator": "diaphragm",
            "line_number": "2750.001",
        },
        {"id": "GateValve-1", "tag": "HV-1001", "valve_type": "gate"},
    ],
    "instruments": [
        {"id": "PIF-1", "tag": "PIS-275003", "function_code": "PIS", "loop_number": "275003"},
        {"id": "PIF-2", "tag": "FT-201", "function_code": "FT", "loop_number": "201"},
    ],
    "edges": [
        {
            "id": "PipingNetworkSegment-1",
            "from_id": "Nozzle-1",
            "to_id": "OperatedValve-1",
            "edge_type": "process",
            "line_number": "2750.001",
            "diameter": "DN 200",
        },
        {"id": "PipingNetworkSegment-2", "from_id": "OperatedValve-1", "to_id": "ProcessColumn-1"},
    ],
    "off_page_connectors": [
        {"id": "OPC-1", "tag": "2765", "direction": "outlet"},
        {"id": "OPC-2", "tag": "IN-01", "direction": "inlet"},
    ],
}


def _counts(data: dict) -> dict[str, int]:
    return {k: len(v) for k, v in data.items()}


class TestSerialize:
    def test_emits_plantmodel_with_proteus_structure(self):
        xml = serialize_to_dexpi_xml(EXTRACTION, drawing="C02V03")
        root = ET.fromstring(xml)
        assert root.tag == "PlantModel"
        info = root.find("PlantInformation")
        assert info is not None
        assert info.get("SchemaVersion") == "4.1.1"
        assert info.get("Discipline") == "PID"
        # required Proteus element types are present
        tags = {el.tag for el in root.iter()}
        for required in (
            "Equipment",
            "Nozzle",
            "PipingNetworkSystem",
            "PipingNetworkSegment",
            "PipingComponent",
            "ProcessInstrumentationFunction",
            "PipeOffPageConnector",
            "PlantStructureItem",
        ):
            assert required in tags

    def test_component_class_and_uri_attributes_present(self):
        root = ET.fromstring(serialize_to_dexpi_xml(EXTRACTION))
        for el in root.iter():
            cls = el.get("ComponentClass")
            if cls:
                assert el.get("ComponentClassURI", "").startswith("http")

    def test_isa_tags_split_into_function_code_and_loop_number(self):
        root = ET.fromstring(serialize_to_dexpi_xml(EXTRACTION))
        pif = next(
            el
            for el in root.iter("ProcessInstrumentationFunction")
            if el.get("ID") == "PIF-1"
        )
        attrs = {ga.get("Name"): ga.get("Value") for ga in pif.iter("GenericAttribute")}
        assert attrs["ProcessInstrumentationFunctionCategoryAssignmentClass"] == "P"
        assert attrs["ProcessInstrumentationFunctionsAssignmentClass"] == "IS"
        assert attrs["ProcessInstrumentationFunctionNumberAssignmentClass"] == "275003"

    def test_valve_nested_in_matching_line_segment(self):
        root = ET.fromstring(serialize_to_dexpi_xml(EXTRACTION))
        seg = next(
            el
            for el in root.iter("PipingNetworkSegment")
            if el.get("ID") == "PipingNetworkSegment-1"
        )
        valve_ids = {
            el.get("ID")
            for el in seg.iter("PipingComponent")
            if el.get("ComponentClass", "").endswith("Valve")
        }
        assert "OperatedValve-1" in valve_ids
        # unmatched valve falls back to the first segment
        assert "GateValve-1" in valve_ids

    def test_accepts_legacy_graph_shape(self):
        graph = {
            "nodes": [{"id": "n1", "type": "Pump", "tag": "P-1", "bbox": [0, 0, 10, 10]}],
            "edges": [{"source": "n1", "target": "n2", "type": "pipe"}],
        }
        back = parse_dexpi_xml(serialize_to_dexpi_xml(graph))
        assert back["nodes"] == [{"id": "n1", "tag": "P-1", "type": "Pump"}]
        assert back["edges"][0]["from_id"] == "n1"
        assert back["edges"][0]["to_id"] == "n2"


class TestRoundTrip:
    def test_parse_of_serialize_preserves_counts_and_tags(self):
        """AC2: equipment, piping and instrumentation counts and tags survive."""
        back = parse_dexpi_xml(serialize_to_dexpi_xml(EXTRACTION))
        assert _counts(back) == {
            "nodes": 2,
            "valves": 2,
            "instruments": 2,
            "edges": 2,
            "off_page_connectors": 2,
        }
        assert {n["tag"] for n in back["nodes"]} == {"K 2750", "P-101A"}
        assert {v["tag"] for v in back["valves"]} == {"FCV-104.01", "HV-1001"}
        assert {i["tag"] for i in back["instruments"]} == {"PIS-275003", "FT-201"}
        assert back["edges"][0]["line_number"] == "2750.001"
        assert {o["direction"] for o in back["off_page_connectors"]} == {"inlet", "outlet"}

    def test_empty_extraction_still_produces_valid_document(self):
        xml = serialize_to_dexpi_xml({})
        root = ET.fromstring(xml)
        assert root.tag == "PlantModel"
        back = parse_dexpi_xml(xml)
        assert all(not v for v in back.values())


class TestParse:
    def test_malformed_xml_rejected_with_clear_error(self):
        """AC4: no bare except — a clear ValueError, not a swallowed failure."""
        with pytest.raises(ValueError, match="malformed DEXPI XML"):
            parse_dexpi_xml("<PlantModel><Equipment>")

    def test_non_plantmodel_root_rejected(self):
        with pytest.raises(ValueError, match="not a DEXPI document"):
            parse_dexpi_xml("<Foo><Bar/></Foo>")

    def test_minimal_hand_built_proteus_fixture(self):
        """AC3 shape: a real-style Proteus doc (namespace-free, ComponentClass attrs)."""
        xml = """<?xml version="1.0"?>
<PlantModel>
  <PlantInformation Application="Dexpi" SchemaVersion="4.1.1"/>
  <Equipment ID="V-1" ComponentClass="ProcessVessel" ComponentClassURI="http://x">
    <GenericAttributes Set="DexpiAttributes" Number="1">
      <GenericAttribute Name="TagNameAssignmentClass" Value="V-101"/>
    </GenericAttributes>
  </Equipment>
  <PipingNetworkSystem ID="PipingNetworkSystem-1" ComponentClass="PipingNetworkSystem">
    <PipingNetworkSegment ID="PipingNetworkSegment-1" ComponentClass="PipingNetworkSegment">
      <PipingComponent ID="BallValve-1" ComponentClass="BallValve" ComponentClassURI="http://x"/>
      <Connection FromID="V-1" ToID="BallValve-1"/>
    </PipingNetworkSegment>
  </PipingNetworkSystem>
  <ProcessInstrumentationFunction ID="PIF-9" ComponentClass="ProcessInstrumentationFunction"/>
  <PipeOffPageConnector ID="OPC-9" ComponentClass="FlowOutPipeOffPageConnector"/>
</PlantModel>"""
        back = parse_dexpi_xml(xml)
        assert _counts(back) == {
            "nodes": 1,
            "valves": 1,
            "instruments": 1,
            "edges": 1,
            "off_page_connectors": 1,
        }
        assert back["nodes"][0]["tag"] == "V-101"
        assert back["edges"][0]["from_id"] == "V-1"


class TestApi:
    """AC1: export through an API call as well as the function."""

    @pytest.fixture
    def client(self, tmp_path, monkeypatch):
        from fastapi.testclient import TestClient

        import src.config as config_module
        import src.definitions.store as store_module
        from src.api.main import create_app
        from src.definitions.store import DefinitionStore

        monkeypatch.setattr(store_module, "_store", DefinitionStore(base_dir=tmp_path / ".adep"))
        monkeypatch.setattr(config_module.settings, "auth_enabled", False)
        return TestClient(create_app())

    def test_export_and_parse_endpoints(self, client):
        r = client.post("/api/v1/dexpi/export", json={"extraction": EXTRACTION})
        assert r.status_code == 200
        xml = r.json()["dexpi_xml"]
        assert xml.startswith("<PlantModel")

        r = client.post("/api/v1/dexpi/export", json={"extraction": EXTRACTION, "raw": True})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/xml")

        r = client.post("/api/v1/dexpi/parse", json={"xml": xml})
        assert r.status_code == 200
        assert len(r.json()["nodes"]) == 2

        r = client.post("/api/v1/dexpi/parse", json={"xml": "<broken>"})
        assert r.status_code == 422


class TestSplitIsaTag:
    @pytest.mark.parametrize(
        "tag,prefix,middle,number",
        [
            ("PIS-275003", "P", "IS", "275003"),
            ("K 2750", "K", "", "2750"),
            ("FCV-104.01", "F", "CV", "104.01"),
            ("XV-201A", "X", "V", "201A"),
        ],
    )
    def test_splits(self, tag, prefix, middle, number):
        assert split_isa_tag(tag) == (prefix, middle, number)

    def test_unsplittable_returns_tag_as_number(self):
        assert split_isa_tag("???") == ("", "", "???")
