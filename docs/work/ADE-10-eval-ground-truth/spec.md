# ADE-10 — Evaluation ground truth does not match the documents: all .expected.json fixtures contain invented values

Status: draft · Risk: medium · Jira: ADE-10

## Repro

Environment / version / commit where it fails: `master` @ 72f6c30 (2026-12-15), Windows.
Audit method: `pdftotext -layout` (xpdf 4.06) on every fixture's document + value-presence
check (Node script, `C:\Dev\resources\audit\audit.mjs`; PyMuPDF unavailable in-session —
see notes.md).

1. For each `sample-data/**/*.expected.json`, extract the sibling document's text and check
   whether every value in `expected` appears in it.
2. Result: **all 11 fixtures audited; every text-extractable document mismatches.**

| Fixture | Document actually contains | expected.json claims |
|---|---|---|
| bank-statements/sample-bank-statement-01 | SampleFile statement, period 2026-03-01→31, opening 2,450.55, closing 3,126.80 | "First National Bank", "John Smith", 2024-01 period, 5,420.50/6,185.75 |
| invoices/sample-invoice-01 | Real Contoso→Microsoft invoice, INV-100, dated 11/15/2019, total $110.00 | INV-2024-0042, 2024-03-15, Contoso Ltd, $1,356.25 |
| invoices/sample-invoice-02 | "SampleFile Invoice Fixture", INV-2026-0313, total $160.92 | INV-2023-1001, Northwind Traders, $488.25 |
| invoices/sample-invoice-03 (JPG) | Real Annie International shipping invoice — needs OCR, unverifiable in-session | ANN-INT-2024-0587 etc. (unverified) |
| invoices/sample-invoice-04 (JPG) | 1893 handwritten statement of expenses — needs OCR | mostly empty/zero values (unverified) |
| pay-stub-01-understanding-les | Real DFAS LES, pay date 200225, period Dec 2020, net .00 | invented 2024 LES values |
| pay-stub-02-civilian-les-sample | Real civilian LES, period ending 07/17/10, pay 07/29/10, gross 1,896.31, net 1,374.43 | invented 2024 values |
| purchase-order-01-template | **Blank PO template** — no values exist to extract | fully invented PO-2024-0156 etc. |
| purchase-order-02-sf1449 | **Blank SF1449 form** — no values exist | invented SPE7L1-24-P-0042 etc. |
| utility-bill-01 | Real 2015 Pepco bill, acct 0123 4567 890, period Apr 4–May 5 2015 | invented 2024 ConEd-style values |
| utility-bill-02 | Real FirstEnergy explainer, acct 111 222 333 444, period Mar 25–Apr 23 2024, due May 17 2024 | invented values |

Automated repro (the check that does not exist yet — it is AC3 and fails today by
construction): a test that loads each fixture, extracts the document text, and asserts
every `expected` value is present. On current fixtures it fails for ~90% of fields.

Reproducibility: always — deterministic text comparison, no model involved.

## Expected

`*.expected.json` files contain ground truth read from the actual documents, so that
`src/eval/` accuracy reports and `src/tests/test_integration_real.py` measure real
extraction quality. Per Jira AC1/AC2/AC3.

## Actual

Every audited fixture's `expected` block was authored synthetically — plausible-looking
values that appear in no document. Root pattern confirmed in all 9 text-extractable PDFs;
the 2 JPG fixtures could not be OCR-checked in-session (Python blocked, see notes.md)
but show the same signature. Two fixtures pair **blank templates** with invented values,
so no correct `expected` content exists for them at all.

## Root cause (with evidence)

- Where: `sample-data/**/*.expected.json` (data files); the gap that let it persist is
  `src/tests/test_expected_fixtures.py` — it asserts fixture *structure* (required keys,
  field names, counts) but never that values appear in the document; and
  `src/eval/fixtures.py::load_expected_fixtures` loads values unchecked.
- Why it fails: the fixtures were generated as plausible synthetic data rather than
  transcribed from the documents, and no check ever compared them.
- Introduced by: commit `4c1c566` (2026-08-19, "SCRUM-479…500 — 9 sprint-7 bug fixes"),
  which added all expected.json files in one sweep. Precedent: ADE-9 removed one
  duplicate bank-statement fixture for the same reason and left a comment predicting
  this ticket.
- Evidence: `pdftotext` output quoted in Repro; `git show 4c1c566` adds the files;
  `test_expected_fixtures.py` contains only structural assertions.

## Blast radius

- Consumers: `src/eval/benchmark_suite.py::run_benchmark_suite` (accuracy reports in
  `.adep/reports/`), `src/tests/test_integration_real.py` + `test_integration_harness.py`
  (integration tests gated on credentials), `src/eval/accuracy.py` scoring.
- All published/derived accuracy numbers against these fixtures are meaningless until
  corrected; historical reports should be treated as void.
- `test_expected_fixtures.py` "core fields" assertions require fields (e.g.
  `bank_name`, `account_number`, `total_credits`) that the **real** documents do not
  contain — correcting fixtures to truth will break those assertions unless the test is
  relaxed to check fixture schema rather than mandated fields.
- Two fixtures (blank PO template, blank SF1449) cannot have truthful `expected`
  values; two JPG fixtures need OCR/manual transcription.
- No runtime/user-facing impact; evaluation-only defect. Present since 2026-08-19.

## Regression criterion (AC1)

AC1: a new test (proposed `src/tests/test_expected_fixture_values.py`) fails on the
current fixtures and passes after correction: for every fixture whose document yields
extractable text, each `expected` value must be found in that text under the fixture's
normalization rules (numbers within `tolerances`, dates normalized, strings
case-insensitive substring). Fixtures that cannot be machine-verified must carry an
explicit `verification` block (`status: pending-ocr|manual|not-applicable`, `checked_at`,
`method`) — a meta-assertion fails if the block is missing, so unverifiable fixtures
cannot silently pass.

AC2: every one of the 11 fixtures is either corrected to document-verified values or
explicitly marked pending with a linked follow-up; the two blank-template fixtures are
resolved per the owner's decision below.

AC3: `test_expected_fixtures.py` structural assertions are adjusted so they check the
fixture schema (required keys, types, tolerances for numeric fields) rather than
mandating field names the real documents may not contain.

## Fix constraints

- `sample-data/` stays committed (project rule); only `*.expected.json` contents and the
  fixture schema/tests change — no document files touched.
- Fixture JSON schema stays backward compatible: new `verification` block is optional
  for old consumers (`load_expected_fixtures` ignores unknown keys already).
- Values must be transcribed from documents, not re-invented; where a document lacks a
  field, the field is omitted rather than fabricated.
- No new dependencies; text extraction uses PyMuPDF (already a dependency).

## Risks

- Correcting fixtures will initially *lower* measured accuracy (the eval was scoring
  against fiction) — expected and desirable; note it in the PR.
- Relaxing core-field assertions could hide genuinely missing fields — mitigated by
  keeping per-fixture required-field checks where the document supports them.
- JPG fixtures may stay `pending-ocr` after this item; that is acceptable per AC2 as
  long as the marker is explicit and a follow-up exists.

## Resolved decisions (owner delegated, 2026-12-15)

- Blank-template fixtures (`sample-purchase-order-01-template.pdf`,
  `sample-purchase-order-02-sf1449.pdf`): **`verification.status: not-applicable`, empty
  `expected`, excluded from accuracy scoring.** Rationale: no values exist to transcribe;
  replacing documents is a content-acquisition task, not a defect fix. A follow-up Jira
  item will track sourcing filled PO/SF1449 samples.
- JPG fixtures (`sample-invoice-03.jpg`, `sample-invoice-04.jpg`): **`pending-ocr`** with
  a follow-up for OCR transcription. `sample-invoice-04.jpg` (handwritten 1893 statement)
  is expected to land `not-applicable` for standard invoice fields — the transcriber
  decides per-field; fields the document cannot support are omitted, not invented.
- Fixture `expected` blocks contain **only fields the document actually shows**; absent
  fields are omitted (never fabricated), and `test_expected_fixtures.py` core-field
  assertions are relaxed to schema checks per AC3.
