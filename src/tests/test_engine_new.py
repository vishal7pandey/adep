"""New-engine API path tests (ADE-32). Hermetic: no LLM, no network."""

from __future__ import annotations

import pytest

from src.agent.state import RunStatus
from src.api import engine_new

EXTRACTION = {
    "nodes": [{"id": "n1", "tag": "K-1", "type": "column"}],
    "valves": [{"id": "v1", "tag": "FV-1", "valve_type": "gate"}],
    "instruments": [{"id": "i1", "tag": "PT-101"}],
    "edges": [{"id": "e1", "from_id": "n1", "to_id": "v1", "edge_type": "process"}],
    "off_page_connectors": [{"id": "o1", "tag": "OUT-1", "direction": "outlet"}],
}


class TestEngineSelection:
    def test_default_is_legacy(self, monkeypatch):
        monkeypatch.setattr(engine_new.settings, "engine", "legacy")
        assert engine_new.engine_for_task("graph_extraction") is None

    def test_new_engine_only_for_supported_task_types(self, monkeypatch):
        monkeypatch.setattr(engine_new.settings, "engine", "new")
        assert engine_new.engine_for_task("graph_extraction") == "new"
        assert engine_new.engine_for_task("extraction") is None
        assert engine_new.engine_for_task("classification") is None


class TestGraphMapping:
    def test_categories_become_typed_nodes_and_edges(self):
        graph = engine_new._extraction_to_graph(EXTRACTION)
        # 1 node + 1 valve + 1 instrument + 1 off-page connector = 4 nodes
        assert len(graph["nodes"]) == 4
        types = {n["type"] for n in graph["nodes"]}
        assert "column" in types and "valve" in types and "instrument" in types
        assert graph["edges"] == [
            {"id": "e1", "source": "n1", "target": "v1", "type": "process"}
        ]

    def test_legacy_edge_shape_source_target(self):
        graph = engine_new._extraction_to_graph(
            {"edges": [{"source": "a", "target": "b"}]}
        )
        assert graph["edges"][0]["source"] == "a"
        assert graph["edges"][0]["target"] == "b"


class TestBuildGraphResult:
    def test_result_serializes_to_api_shape(self):
        from src.api.run_engine import serialize_extraction_result

        result = engine_new.build_graph_result(
            run_id="run-1",
            extraction=EXTRACTION,
            usage={"total_tokens": 1234, "cost_usd": 0.05, "calls": 8},
            status=RunStatus.COMPLETE,
        )
        serialized = serialize_extraction_result(
            "run-1", "def-1", "/tmp/pid.png", result, {"task_type": "graph_extraction"}
        )
        assert serialized["status"] in {"completed", "partial", "max_iterations_reached"}
        assert serialized["total_tokens"] == 1234
        assert serialized["total_cost_usd"] == pytest.approx(0.05)
        assert serialized["graph"]["nodes"]
        assert serialized["graph"]["serialized_output"]["dexpi"].startswith("<PlantModel")

    def test_dexpi_xml_serialized_when_absent_from_extraction(self):
        result = engine_new.build_graph_result(
            run_id="run-2",
            extraction=EXTRACTION,
            usage={},
            status=RunStatus.COMPLETE,
        )
        assert result.serialized_output["dexpi"].startswith("<PlantModel")

    def test_existing_dexpi_xml_passthrough(self):
        extraction = dict(EXTRACTION, dexpi_xml="<PlantModel/>")
        result = engine_new.build_graph_result(
            run_id="run-3",
            extraction=extraction,
            usage={},
            status=RunStatus.PARTIAL,
        )
        assert result.serialized_output["dexpi"] == "<PlantModel/>"
        assert result.is_complete is False
