# ADE-14 — DEXPI 1.3 / Proteus 4.1.1 XML export and import

## Problem

`to_dexpi_xml` in the new engine is a stub returning "not available", and the
old `serialize_graph(format="dexpi_xml")` emits a hand-rolled pseudo-DEXPI
document that is not valid Proteus/DEXPI. Charter C2 requires a real DEXPI XML
export.

## Requirements

- Emit a real Proteus `<PlantModel>` (SchemaVersion 4.1.1): PlantInformation,
  minimal PlantStructure chain, Equipment+Nozzle, PipingNetworkSystem /
  Segment / Component, ProcessInstrumentationFunction, PipeOffPageConnector —
  with ComponentClass and ComponentClassURI attributes.
- Split ISA tags into function code and loop number (instruments carry the
  Proteus split attributes).
- `parse_dexpi_xml` reads Proteus documents back into the extraction
  categories; malformed XML and non-PlantModel roots raise clear errors.
- Export reachable both as a function (`src.dexpi.serialize_to_dexpi_xml`) and
  an API call (`POST /api/v1/dexpi/export`; `POST /api/v1/dexpi/parse` for the
  reverse direction).
- The engine's `to_dexpi_xml` tool calls the real serializer.

## Acceptance criteria (from Jira ADE-14)

- AC1: extraction -> DEXPI XML via API call and function.
- AC2: parse(serialize(x)) preserves equipment/piping/instrument counts and tags.
- AC3: a real DEXPI reference Proteus file parses without error (verified
  locally against pyDEXPI's dexpi_training_test_cases; files not committed).
- AC4: malformed XML rejected with a clear error.
- AC5: unit tests run in CI without LLM or network.

## Design notes

- Pure stdlib `xml.etree`; deterministic; no new dependencies (pyDEXPI was
  evaluated and rejected: it targets DEXPI 2.0.1, while the eval ground truth
  and charter target Proteus 4.1.1 / DEXPI 1.3).
- Valves/OPCs nest inside the PipingNetworkSegment whose line_number matches;
  unmatched attach to the first segment (or the system when edge-less).
- The serializer also accepts the legacy graph shape
  ({nodes:[{id,type,tag,bbox}], edges:[{source,target}]}) so the old engine's
  graph dicts can reuse it.
