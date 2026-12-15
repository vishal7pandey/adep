# ADE-10 notes

## 2026-12-15 — diagnosis session

- Jira grooming done same day: ADE-16/17/18 moved In Progress → To Do (parked/decision),
  `parked` label added to ADE-23/24/25/43, ADE-10 → High + labels `evaluation`, `charter-prereq`.
- Environment note (corrected): **python.exe is NOT fully blocked.** A working
  CPython 3.14.6 lives at `C:\Users\yedna\AppData\Local\Python\pythoncore-3.14-64\`
  (shim: `C:\Users\yedna\AppData\Local\Python\bin\python.exe`) with pytest, pypdf,
  pdfminer.six, pydantic — and `PYTHONPATH=. python -m pytest src/tests/test_expected_fixtures.py`
  passes (20 tests). What IS blocked: the uv-managed CPython builds, the project `.venv`
  launcher, `uv run`'s isolated build env, and native extension DLLs (pymupdf's `_mupdf.pyd`
  fails to load). So: pure-Python works; anything needing the project venv or native
  wheels does not. Pre-commit hooks and the full suite still can't run locally.
- Audit method: `pdftotext` (xpdf) + pdfminer.six cross-check — both confirm every
  text-extractable fixture mismatches (see spec.md › Repro). The 2 JPG fixtures still
  need OCR (pytesseract present but no tesseract binary; paddleocr unusable).
- Audit result (pdftotext on all text-extractable docs): **every** `.expected.json` is
  fabricated, not just bank-statements. Details in spec.md › Actual.
- Precedent: ADE-9 already removed one duplicate bank-statement fixture whose expected
  values were invented; its comment in `src/tests/test_expected_fixtures.py` says to
  raise the count back "once a genuinely different bank statement with verified expected
  values is added" — i.e. the project already knows this class of defect.
- Introduced by commit `4c1c566` (2026-08-19, "SCRUM-479…500 — 9 sprint-7 bug fixes"),
  which added all 12 expected.json files in one sweep.

## 2026-12-15 — spec approved, decisions resolved, plan drafted

- Owner approved spec.md in conversation and delegated the two NEEDS CLARIFICATION items:
  - PO-01/02 blank templates → `not-applicable` + empty expected + excluded from scoring.
  - invoice-03/04 JPGs → `pending-ocr` + follow-up.
- Follow-ups filed: **ADE-83** (OCR transcription for the two JPG fixtures),
  **ADE-84** (source filled PO/SF1449 samples).
- factory CLI (`factory.exe`) is also Device-Guard-blocked on this machine, so
  `factory approve` cannot run here; approvals must be recorded by hand in item.yaml.
- plan.md drafted (status still `draft` until approvals are recorded).

## 2026-12-15 — implementation

- Baseline: `pytest src/tests/test_expected_fixtures.py` + `test_integration_harness.py`
  → 53 passed, 1 failed (`test_integration_marker_registered` shells out to
  `uv run pytest --markers`, which is Device-Guard-blocked locally — env-only
  failure, unrelated). Full suite cannot run locally (project venv blocked);
  CI covers it.
- T3 transcription details: all values cross-checked with pdfminer.six extraction;
  `check_fixture_grounding` re-verified every fixture with an injected pdfminer
  extractor — 0 problems on all 11.
- Deviations from plan (all AC-preserving):
  - JPG fixtures got **empty** `expected` (plan said keep old values) — the old
    values were fabricated, keeping them would preserve disinformation.
  - Verified count is **7**, not 9: the 2 PO fixtures are `not-applicable`.
  - Date matcher extended beyond plan: MM/DD/YY, YYMMDD (DFAS pay date), and
    "D-D MON YY" LES period ranges are needed by the real pay stubs.
  - `extract_document_text` tries `import pymupdf` then `fitz` (PyMuPDF >=1.26
    canonical name).
- Local verification limit: `test_expected_fixture_values.py` needs PyMuPDF,
  which can't load locally (native DLL blocked) — verified instead via injected
  pdfminer extractor (same assertions, same code path). CI runs the real thing.
- Unrelated findings: none new.

## Review 1 — 2026-12-15

Reviewer note: implementer and reviewer are the same agent session; findings were
re-derived from spec.md and the diff, not from intent.

### AC evidence

| AC | Evidence | Test | Met? |
|----|----------|------|------|
| AC1 grounding test fails on old fixtures, passes after; unverifiable fixtures carry explicit block | `src/tests/test_expected_fixture_values.py`; `src/eval/fixture_check.py`; `verification` blocks in all 11 fixtures | `test_verified_fixture_values_appear_in_document`, `test_every_fixture_declares_verification_status`, `TestValuePresent`, `TestFixtureStatus` | yes (PyMuPDF path pending CI; logic verified via pdfminer injection — 0 problems on all fixtures) |
| AC2 all 11 fixtures corrected or marked pending + follow-ups | 7 verified + 2 not-applicable + 2 pending-ocr; ADE-83/ADE-84 filed | `test_fixture_statuses_cover_all_documents`, `test_not_applicable_fixtures_have_empty_expected` | yes |
| AC3 structural assertions check schema, not mandated field names | `test_expected_fixtures.py::TestFixtureContent` rewritten to schema checks (commit 13a5c13) | `test_typed_fixtures_have_values`, `test_expected_is_nonempty_dict_of_scalars`, `test_all_numeric_fields_have_tolerances` | yes |

### Findings

- **blocker (fixed in review, commit 13a5c13):** empty-string `expected` values
  (invoice-02 dates, bank-statement account fields, pay-stub employee_name)
  contradicted spec "absent fields are omitted" and would fail
  `test_integration_real.py::test_field_accuracy` (field must be extracted AND
  match ""); per-type mandated field names also violated AC3. Fixed: fields
  omitted, TestFixtureContent converted to schema checks.
- **nit:** `_document_dates` treats any 6-digit number as a YYMMDD candidate —
  can only add false-positive date candidates, never hide a missing one.
- **nit:** `_US_DATE_RE` assumes MM/DD order for ambiguous dates; all current
  fixtures are US-format documents.
- **nit:** `test_fixture_statuses_cover_all_documents` hardcodes the verified
  count (7); intentional tripwire, will need bumping when ADE-83/84 land.

### CI

Pending at review time (backend, frontend, docker-build, sonarcloud, verify,
CodeQL Analyze ×3). `python .factory/verify.py` → OK locally.

### Verdict

ready for human merge — pending green CI. No open blockers or should-fix.
