# ADE-14 — test plan

| AC | Test | File |
|----|------|------|
| AC1 | `TestApi::test_export_and_parse_endpoints` | `src/tests/test_dexpi.py` |
| AC2 | `TestRoundTrip::test_parse_of_serialize_preserves_counts_and_tags` | same |
| AC3 | real-file parse verified manually vs pyDEXPI training cases; `TestParse::test_minimal_hand_built_proteus_fixture` covers the schema shape in CI | same |
| AC4 | `TestParse::test_malformed_xml_rejected_with_clear_error`, `test_non_plantmodel_root_rejected` | same |
| AC5 | all tests hermetic (no LLM/network); `TestSerialize` structure/attrs/ISA-split/nesting tests | same |

## Audit

`python -m pytest src/tests/test_dexpi.py` — 18 passed locally (TestApi errors
locally only because PyMuPDF's native DLL is Device-Guard-blocked on this
machine; it runs in CI). `ruff check` clean on all touched files. Real-file
AC3 check run against 6 pyDEXPI reference XMLs — all parsed without error.
