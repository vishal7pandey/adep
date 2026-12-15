"""New-engine (pydantic-ai) execution path for the API [ADE-32 / charter C3].

Selected by ``ADE_ENGINE=new`` for definitions whose task_type the new engine
supports (``graph_extraction`` — P&ID digitization). Everything else falls back
to the legacy LangGraph path so the API contract is unchanged either way.

The run lifecycle (auth, rate limiting, budgets, run persistence, SSE) is the
same as the legacy path — this module only replaces the extraction step and
maps its output onto the same ``GraphExtractionResult`` shape the serializer
expects.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from src.config import settings

logger = logging.getLogger(__name__)

# task_types the new engine can serve today. Everything else uses the legacy path.
SUPPORTED_TASK_TYPES = {"graph_extraction"}
ENGINE_SKILL_BY_TASK = {"graph_extraction": "pid-dexpi-digitizer"}

PROMPT = (
    "Digitize this P&ID into the skill's JSON schema. Use the skill "
    "'pid-dexpi-digitizer' (load it with load_skill). Document id: {doc_id}. "
    "Return only the JSON."
)


def engine_for_task(task_type: str) -> str | None:
    """Return the engine name to use for a task_type, or None to defer to config."""
    if settings.engine == "new" and task_type in SUPPORTED_TASK_TYPES:
        return "new"
    return None


def _resolve_doc_id(document_path: str) -> str:
    """document_path may be a stored doc id or a raw file path — handle both."""
    from src.documents.store import get_document_store

    store = get_document_store()
    try:
        store.get_document(document_path)
        return document_path
    except (FileNotFoundError, ValueError):
        return store.import_document(Path(document_path)).doc_id


def _extraction_to_graph(extraction: dict[str, Any]) -> dict[str, Any]:
    """Map the engine's five categories onto the frontend graph shape.

    Equipment/instruments/valves/off-page connectors all become graph nodes
    (typed); edges become {source, target} links. Category lists that are
    absent contribute nothing.
    """
    nodes: list[dict[str, Any]] = []
    for category in ("nodes", "valves", "instruments", "off_page_connectors"):
        for item in extraction.get(category) or []:
            if isinstance(item, dict):
                nodes.append(
                    {
                        "id": item.get("id") or item.get("tag") or f"{category}-{len(nodes)}",
                        "type": item.get("type") or category[:-1],
                        "tag": item.get("tag"),
                        "confidence": item.get("confidence", 0.0),
                    }
                )
    edges = [
        {
            "id": e.get("id") or f"edge-{i}",
            "source": e.get("from_id") or e.get("source"),
            "target": e.get("to_id") or e.get("target"),
            "type": e.get("edge_type") or e.get("type") or "pipe",
        }
        for i, e in enumerate(extraction.get("edges") or [])
        if isinstance(e, dict)
    ]
    return {"nodes": nodes, "edges": edges}


def build_graph_result(
    *,
    run_id: str,
    extraction: dict[str, Any],
    usage: dict[str, Any],
    status: str,
    total_cycles: int = 0,
) -> Any:
    """Build a GraphExtractionResult the API serializer already understands."""
    from src.agent.state import RunStatus
    from src.agent.validator import GapReport
    from src.templates.base import GraphExtractionResult

    graph = _extraction_to_graph(extraction)
    serialized_output: dict[str, str] = {}
    if extraction.get("dexpi_xml"):
        serialized_output["dexpi"] = extraction["dexpi_xml"]
    else:
        try:
            from src.dexpi import serialize_to_dexpi_xml

            serialized_output["dexpi"] = serialize_to_dexpi_xml(extraction)
        except (TypeError, ValueError) as exc:
            logger.warning("run %s: DEXPI serialization skipped: %s", run_id, exc)

    node_count = len(graph["nodes"])
    edge_count = len(graph["edges"])
    is_complete = status == RunStatus.COMPLETE
    gap_report = GapReport(
        gaps=[],
        satisfied=[f"{c}:{n}" for c, n in (("nodes", node_count), ("edges", edge_count))],
        is_complete=is_complete,
        total_fields=2,
    )
    return GraphExtractionResult(
        is_complete=is_complete,
        graph=graph,
        gap_report=gap_report,
        trace=[],
        total_cycles=total_cycles,
        status=status,
        token_usage_summary={
            "total_tokens": usage.get("total_tokens", 0),
            "total_cost_usd": usage.get("cost_usd", 0.0),
            "total_calls": usage.get("calls", 0),
        },
        serialized_output=serialized_output,
    )


async def execute_new_engine_run(
    *,
    run_id: str,
    definition_id: str,
    document_path: str,
    task_type: str,
    store: Any,
    emitter: Any = None,
) -> dict[str, Any]:
    """Run the pydantic-ai engine and return the serialized ExtractionRun dict.

    Raises on hard failure (the caller's exception path handles persistence of
    the failed run the same way the legacy path does).
    """
    from pydantic_ai.usage import UsageLimits

    from src.agent.state import RunStatus
    from src.api.run_engine import serialize_extraction_result
    from src.engine import agent as engine_agent
    from src.engine.usage import usage_context

    skill_id = ENGINE_SKILL_BY_TASK.get(task_type, "pid-dexpi-digitizer")
    doc_id = await asyncio.to_thread(_resolve_doc_id, document_path)

    state = engine_agent.ExtractionState(document_id=doc_id, skill_id=skill_id)
    with usage_context() as ledger:
        result = await asyncio.to_thread(
            engine_agent.build_agent().run_sync,
            PROMPT.format(doc_id=doc_id),
            deps=state,
            usage_limits=UsageLimits(request_limit=30),
        )

    import json

    try:
        output = json.loads(result.output)
    except (json.JSONDecodeError, TypeError):
        output = {}
    extraction = dict(output) if isinstance(output, dict) else {}
    if state.extraction:
        merged = dict(extraction)
        merged.update(state.extraction)
        extraction = merged

    has_content = bool(
        extraction.get("nodes") or extraction.get("edges") or extraction.get("valves")
    )
    status = RunStatus.COMPLETE if has_content else RunStatus.PARTIAL
    graph_result = build_graph_result(
        run_id=run_id,
        extraction=extraction,
        usage=ledger.summary(),
        status=status,
    )
    serialized = serialize_extraction_result(
        run_id,
        definition_id,
        document_path,
        graph_result,
        {"task_type": task_type},
    )
    serialized["engine"] = "new"
    serialized["execution_mode"] = "engine_v2"

    try:
        existing = store.get_run(run_id)
        existing.update(serialized)
        store.update_run(run_id, existing)
    except FileNotFoundError:
        store.save_run(run_id, serialized)

    if emitter is not None:
        emitter.emit_complete(
            "completed" if is_complete_status(status) else "max_iterations_reached",
            run_id=run_id,
            execution_mode="engine_v2",
        )
    logger.info(
        "Run %s completed via new engine (execution_mode=engine_v2)",
        run_id,
        extra={"run_id": run_id, "engine": "new", "usage": ledger.summary()},
    )
    return serialized


def is_complete_status(status: str) -> bool:
    from src.agent.state import RunStatus

    return status == RunStatus.COMPLETE
