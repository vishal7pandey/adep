# ADE-14 — plan

1. `src/dexpi/proteus.py` — `serialize_to_dexpi_xml`, `parse_dexpi_xml`,
   `split_isa_tag`; class->RDL-URI table; Proteus hierarchy emission.
2. `src/api/routes/dexpi.py` + registration in `src/api/main.py` —
   POST /api/v1/dexpi/export (JSON or raw XML) and /dexpi/parse.
3. `src/engine/agent.py` — `to_dexpi_xml` tool calls the real serializer.
4. `src/tests/test_dexpi.py` — structure, round-trip, malformed input,
   legacy graph shape, ISA split, API endpoints.

Verified: 18 hermetic tests pass locally; real Proteus files from
pyDEXPI/data/dexpi_training_test_cases parse cleanly (AC3, on-demand files,
not committed). API endpoint test requires the full app import (PyMuPDF) —
covered by CI.
