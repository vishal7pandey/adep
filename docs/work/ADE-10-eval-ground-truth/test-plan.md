# ADE-10 — Test plan: Evaluation ground truth does not match the documents

Status: draft · Risk: medium · Jira: ADE-10

Test framework and conventions found: pytest, tests in `src/tests/`, run with
`uv run pytest src/tests/ -v -m "not integration"` (CI); locally
`PYTHONPATH=. python -m pytest <file>` under pythoncore 3.14 works for pure-Python
tests. Fixtures are plain JSON under `sample-data/`; text extraction via PyMuPDF
(`fitz`, project dependency) with pdfminer.six as local cross-check.

| AC | Level | Test (name/path) | Happy | Boundary | Negative | Status |
|----|-------|------------------|-------|----------|----------|--------|
| AC1 | integration | `src/tests/test_expected_fixture_values.py::test_verified_fixture_values_appear_in_document` | fixture with `verification.status=verified` and text PDF (e.g. corrected bank-statement-01) → every `expected` value found in extracted text → pass | numeric field matched within `tolerances` (e.g. 2450.55 vs "2,450.55"); date matched across ISO↔US formats; empty-string expected value skipped | fixture marked `verified` but a value absent from document → test fails listing the field; PDF with no extractable text but `verified` status → fails (must be pending-*) | planned |
| AC1 | unit | `src/tests/test_expected_fixture_values.py::test_every_fixture_declares_verification_status` | all 11 fixtures have `verification.status` in the allowed set | n/a: fixed enum, no boundary | fixture missing `verification` or with unknown status → fails | planned |
| AC1 | unit | `src/tests/test_fixture_check.py::test_value_present_*` (numbers, dates, strings, tolerances) | "2,450.55" matches 2450.55; "03/15/2024" matches "2024-03-15"; "Contoso Ltd" matches "CONTOSO LTD." | tolerance edge: diff == tolerance passes, diff > tolerance fails; empty expected string → skipped | gibberish value, wrong-format date, None → not found | planned |
| AC2 | integration | `src/tests/test_expected_fixture_values.py::test_fixture_statuses_cover_all_documents` | 9 PDF fixtures `verified`; 2 PO fixtures `not-applicable` with empty `expected`; 2 JPG fixtures `pending-ocr` | n/a: exact status set asserted | any fixture left without corrected values AND without a pending/n-a status → fails | planned |
| AC3 | unit | `src/tests/test_expected_fixtures.py` (updated assertions) | fixture with schema-valid structure passes regardless of which field names `expected` contains | `not-applicable` fixture with empty `expected` passes `test_all_have_expected_values` (exempted by status) | fixture missing `document`/`definition_id`, unknown `definition_id`, numeric field without tolerance → fails | planned |

## Regression risk

- `src/tests/test_expected_fixtures.py` — being edited (AC3); must stay green.
- `src/tests/test_integration_harness.py`, `src/tests/test_integration_real.py` —
  consume fixtures; integration-marked, skip without credentials; structure unchanged.
- `src/eval/benchmark_suite.py` consumers — `ExpectedFixture` gains optional field;
  loader change is additive.
- `src/eval/accuracy.py` scoring — untouched; scores will change once fixtures are
  truthful (intended).

## Untestable AC

None — AC2's "listed as a follow-up" is proven by ADE-83/ADE-84 existing (done) plus
the status assertions in the AC2 row.

## Manual checks

None.

## Audit (after implementation)

<!-- Filled by factory-test in audit mode. -->
