"""The run's accumulated extraction and its merge semantics (ADE-76).

The agent's durable memory: findings are written here via update_extraction
as they are perceived, so the final answer does not depend on the model
holding the whole drawing in context.
"""

from __future__ import annotations

from typing import Any


def merge_extraction_patch(state: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Merge an update_extraction patch into the run's accumulated extraction.

    Lists are appended, deduplicated by ``id`` when items carry one (an item
    with the same id replaces the earlier one — corrections win). Dicts merge
    recursively; scalars overwrite. Keys set to None delete the key.
    """
    for key, value in patch.items():
        if value is None:
            state.pop(key, None)
            continue
        existing = state.get(key)
        if isinstance(value, list):
            merged = list(existing) if isinstance(existing, list) else []
            positions = {
                item.get("id"): i for i, item in enumerate(merged) if isinstance(item, dict)
            }
            for item in value:
                item_id = item.get("id") if isinstance(item, dict) else None
                if item_id is not None and item_id in positions:
                    merged[positions[item_id]] = item
                else:
                    if item_id is not None:
                        positions[item_id] = len(merged)
                    merged.append(item)
            state[key] = merged
        elif isinstance(value, dict) and isinstance(existing, dict):
            merge_extraction_patch(existing, value)
        else:
            state[key] = value
    return state
