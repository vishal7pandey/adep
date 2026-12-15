"""update_extraction merge semantics — the ACT phase's durable memory (ADE-76)."""

from src.engine.extraction import merge_extraction_patch


def test_lists_append_across_patches():
    state: dict = {}
    merge_extraction_patch(state, {"nodes": [{"id": "n1", "tag": "P-1"}]})
    merge_extraction_patch(state, {"nodes": [{"id": "n2", "tag": "V-2"}]})
    assert [n["id"] for n in state["nodes"]] == ["n1", "n2"]


def test_same_id_replaces_earlier_item():
    state: dict = {}
    merge_extraction_patch(state, {"valves": [{"id": "v1", "tag": "FV-1", "valve_type": "gate"}]})
    merge_extraction_patch(state, {"valves": [{"id": "v1", "tag": "FV-1", "valve_type": "ball"}]})
    assert state["valves"] == [{"id": "v1", "tag": "FV-1", "valve_type": "ball"}]


def test_scalars_overwrite_and_null_deletes():
    state: dict = {}
    merge_extraction_patch(state, {"header": {"drawing_number": "A-1"}, "notes": "x"})
    merge_extraction_patch(state, {"header": {"revision": "B"}, "notes": None})
    assert state == {"header": {"drawing_number": "A-1", "revision": "B"}}


def test_nested_dicts_merge_recursively():
    state: dict = {}
    merge_extraction_patch(state, {"header": {"drawing_number": "A-1"}})
    merge_extraction_patch(state, {"header": {"drawing_title": "P&ID"}})
    assert state["header"] == {"drawing_number": "A-1", "drawing_title": "P&ID"}


def test_items_without_id_append():
    state: dict = {}
    merge_extraction_patch(state, {"edges": [{"from_id": "a", "to_id": "b"}]})
    merge_extraction_patch(state, {"edges": [{"from_id": "a", "to_id": "b"}]})
    assert len(state["edges"]) == 2


def test_categories_accumulate_independently():
    state: dict = {}
    merge_extraction_patch(
        state,
        {
            "nodes": [{"id": "n1"}],
            "instruments": [{"id": "i1"}],
            "edges": [{"id": "e1"}],
        },
    )
    merge_extraction_patch(state, {"nodes": [{"id": "n2"}], "valves": [{"id": "v1"}]})
    assert {k: len(v) for k, v in state.items()} == {
        "nodes": 2,
        "instruments": 1,
        "edges": 1,
        "valves": 1,
    }
