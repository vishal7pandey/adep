# ADE-10 — Evaluation ground truth does not match the documents

Status: draft · Risk: medium · Jira: ADE-10
Created: 2026-12-15 · Slug: eval-ground-truth · Spec: spec.md

## Summary

Replace all fabricated `.expected.json` values with values transcribed from the actual
documents, add a `verification` block to the fixture schema, and add a pytest that fails
when an expected value cannot be found in its document's extracted text. Relax the
structural fixture tests that mandate field names real documents don't contain.

**Size:** M (~1–2 days; most of it careful transcription, not code)

## Current state

- Fixtures: `sample-data/**/*.expected.json` (11 files) — loader
  `src/eval/fixtures.py::load_expected_fixtures` reads `document`, `definition_id`,
  `expected`, `tolerances`, `min_confidence`; unknown keys are ignored, so a new
  `verification` block is backward compatible.
- Structural tests: `src/tests/test_expected_fixtures.py` — asserts counts, known
  `definition_id`s, non-empty `expected`, core field names per type (the part that must
  be relaxed, AC3).
- Consumers: `src/eval/benchmark_suite.py::run_benchmark_suite`,
  `src/tests/test_integration_real.py`, `src/tests/test_integration_harness.py`.
- Text extraction available in-project: PyMuPDF (`fitz`, already a dependency,
  `src/providers/image_cv.py` uses it). pdfminer.six confirmed working locally as a
  cross-check; tesseract/paddle OCR unavailable on this machine for the JPGs.
- Commands: `uv run pytest src/tests/ -v -m "not integration"` (CI); locally
  `PYTHONPATH=. python -m pytest <file>` under pythoncore 3.14 works for pure-Python
  tests (see notes.md — project venv/uv pythons are Device-Guard-blocked).

## Approach

Smallest thing that satisfies the spec: keep the fixture JSON format, add one optional
block, add one checker module + one test file, correct the data.

1. **Schema:** `verification: {status: verified|pending-ocr|pending-manual|
   not-applicable, checked_at, method, note?}` — optional for old consumers; required by
   the new meta-test (AC1).
2. **Checker:** new `src/eval/fixture_check.py` — `extract_text(doc_path) -> str | None`
   (PyMuPDF for PDF, None for images/unsupported), `value_present(value, text,
   tolerance) -> bool` (numbers: formatted-variant + Decimal compare within
   `tolerances`; ISO dates ↔ `MM/DD/YYYY`/`DD/MM/YYYY`/`Month D, YYYY` normalization;
   strings: case-insensitive substring on whitespace/punctuation-normalized text),
   `check_fixture(fixture) -> list[str]` returning missing field names.
3. **Data correction:** transcribe `expected` for the 9 PDF fixtures from extracted
   text; omit fields the document doesn't show. `purchase-order-01/02` →
   `not-applicable` + empty `expected`. `invoice-03/04.jpg` → `pending-ocr` (keep
   existing expected values for now — they are unverified either way; the meta-test
   exempts pending statuses from value assertions).
4. **Tests:** new `src/tests/test_expected_fixture_values.py` — meta-test (every
   fixture has a valid `verification.status`), value test (verified + extractable →
   zero missing), n/a test (not-applicable → empty expected). Edit
   `test_expected_fixtures.py`: replace per-type core-field loops with schema checks
   (known definition_id, `expected` is a dict, numeric fields have tolerances,
   document exists); keep count minimums but let `not-applicable` fixtures carry empty
   `expected`.

**Alternatives rejected**
- *OCR the JPGs now* — no OCR engine runnable on this machine (paddleocr/tesseract
  blocked or absent); deferred to follow-up per spec decision.
- *Replace blank PO/SF1449 documents* — content acquisition, out of scope for a defect
  fix; tracked as follow-up.
- *Put the check in CI only as a script* — a pytest in the gating suite is what makes
  it "cannot silently return" (AC3); a script nobody runs does not.
- */Fit the checker into `load_expected_fixtures`* — loader is used by the benchmark
  suite on every run; verification is a test-time concern, keep it separate.

## Tasks

| # | Task | Files | Serves | Verify by |
|---|------|-------|--------|-----------|
| T1 | Add `verification` to `ExpectedFixture` + loader passthrough | `src/eval/fixtures.py` | AC1, AC2 | existing fixture tests still pass |
| T2 | Write `src/eval/fixture_check.py` (extract + match + check_fixture) | `src/eval/fixture_check.py` | AC1, AC3 | unit tests in T6 |
| T3 | Correct 9 PDF fixtures' `expected` from document text; mark PO-01/02 `not-applicable`; mark JPGs `pending-ocr` | `sample-data/**/**.expected.json` | AC1, AC2 | new value test passes on them |
| T4 | New `test_expected_fixture_values.py` (meta + value + n/a tests) | `src/tests/test_expected_fixture_values.py` | AC1, AC3 | fails on pre-T3 fixtures (verify by git stash check or note), passes after |
| T5 | Relax `test_expected_fixtures.py` core-field assertions → schema checks; handle empty `expected` for n/a | `src/tests/test_expected_fixtures.py` | AC3 | `pytest src/tests/test_expected_fixtures.py` green |
| T6 | Unit tests for `fixture_check` matchers (number/date/string/negative cases) | `src/tests/test_fixture_check.py` | AC1, AC3 | pytest green |
| T7 | File follow-up Jira items (OCR transcription; filled PO/SF1449 samples) | Jira ADE | AC2 | issue keys in notes.md |

## Data, API and migration impact

Fixture JSON gains an optional `verification` object — additive, backward compatible
(`load_expected_fixtures` ignores unknown keys today; T1 makes it a typed field).
No API, schema, config or env changes. No migration; `sample-data/` documents untouched.

## Security and failure modes

No auth/PII/secrets surface — fixture data is already committed public-ish sample
documents. Failure modes: text extraction returns empty for image-only PDFs → treated
as unverifiable and must carry a non-`verified` status (the meta-test enforces this is
deliberate, not silent). Matching false-negatives on odd formats are handled by the
normalization rules + per-fixture `tolerances`; a fixture that can't be verified gets
`pending-*`, never a guessed `verified`.

## Rollout and rollback

Single PR on `fix/ade-10-eval-ground-truth`. No deploy ordering. Accuracy reports will
drop once fixtures are truthful — that is the intended correction, called out in the
PR body. Rollback = revert the commit; fixtures return to fabricated state (harmless,
just wrong).

## Risks and open points

- **Transcription correctness is the real risk** — mitigated by extracting text with two
  independent tools (PyMuPDF in the test, pdfminer locally) and only marking `verified`
  fields that appear verbatim; ambiguous docs get `pending-manual`.
- Les/utility docs are dense/garbled — some fields will be omitted rather than guessed;
  expected coverage per fixture is listed in notes.md during T3.
- If the new value test proves too strict on legit formatting variants, loosen the
  matcher (never loosen by removing fields from `expected` to make it pass).
