# ADE-10 — Test plan: Evaluation ground truth does not match the documents

Status: audited · Risk: medium · Jira: ADE-10

Test framework and conventions found: pytest, tests in `src/tests/`, run with
`uv run pytest src/tests/ -v -m "not integration"` (CI); locally
`PYTHONPATH=. python -m pytest <file>` under pythoncore 3.14 works for pure-Python
tests. Fixtures are plain JSON under `sample-data/`; text extraction via PyMuPDF
(`fitz`, project dependency) with pdfminer.six as local cross-check.

| AC | Level | Test (name/path) | Happy | Boundary | Negative | Status |
|----|-------|------------------|-------|----------|----------|--------|
| AC1 | integration | `src/tests/test_expected_fixture_values.py::test_verified_fixture_values_appear_in_document` | verified fixtures' values found via PyMuPDF text — verified locally with injected pdfminer extractor (0 problems on all 7 verified fixtures); PyMuPDF path runs in CI | numeric tolerance, date-format normalization covered by unit tests | fabricated value → listed as problem, test fails | passing (CI); locally verified via pdfminer injection — PyMuPDF DLL blocked on this machine |
| AC1 | unit | `src/tests/test_expected_fixture_values.py::test_every_fixture_declares_verification_status` | all 11 fixtures declare valid status | n/a: fixed enum | unknown/missing status → fails | passing |
| AC1 | unit | `src/tests/test_fixture_check.py::TestValuePresent` + `TestFixtureStatus` (14 tests) | number/date/string matching across all formats | tolerance boundary, 2-digit years, YYMMDD, LES ranges, comma addresses | gibberish/wrong-date/missing-status/extraction-error cases | passing (42 tests green locally) |
| AC2 | integration | `src/tests/test_expected_fixture_values.py::test_fixture_statuses_cover_all_documents` + `test_not_applicable_fixtures_have_empty_expected` | 7 verified + 2 not-applicable + 2 pending-ocr = 11 | n/a: exact counts asserted | fixture left unverified without pending/n-a status → fails | passing |
| AC3 | unit | `src/tests/test_expected_fixtures.py` (updated assertions) + `test_fixture_check.py` | schema-valid fixtures pass regardless of `expected` field names | `not-applicable`/`pending-*` fixtures exempt from non-empty-expected rule | missing `document`/`definition_id`, unknown `definition_id` → fails | passing (42 tests green locally) |

## Regression risk

- `src/tests/test_expected_fixtures.py` — edited (AC3); green locally (42 passed
  with `test_fixture_check.py`).
- `src/tests/test_integration_harness.py`, `src/tests/test_integration_real.py` —
  consume fixtures; integration-marked, skip without credentials; structure unchanged.
- `src/eval/benchmark_suite.py` consumers — `ExpectedFixture` gains optional field;
  loader change is additive.
- `src/eval/accuracy.py` scoring — untouched; scores will change once fixtures are
  truthful (intended — noted in PR body).

## Untestable AC

None — AC2's "listed as a follow-up" is proven by ADE-83/ADE-84 existing (done) plus
the status assertions above.

## Manual checks

None.

## Audit (after implementation)

- All plan tasks T1–T7 done; commits 3200cef..e78a73f on `fix/ade-10-eval-ground-truth`.
- Deviations recorded in notes.md (empty expected on JPGs, 7-not-9 verified count,
  extended date formats, pymupdf/fitz import fallback).
- `python .factory/verify.py` → OK. `ruff check` on touched files: only
  pre-existing findings in `test_expected_fixtures.py` (I001/E501/F401, covered by
  ADE-20); new files clean.
- Full suite not runnable locally (project venv Device-Guard-blocked); affected
  tests verified with pythoncore pytest + pdfminer injection.
