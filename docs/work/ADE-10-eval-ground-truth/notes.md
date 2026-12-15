# ADE-10 notes

## 2026-12-15 — diagnosis session

- Jira grooming done same day: ADE-16/17/18 moved In Progress → To Do (parked/decision),
  `parked` label added to ADE-23/24/25/43, ADE-10 → High + labels `evaluation`, `charter-prereq`.
- Environment note: **no python.exe can spawn on this machine right now** — Device Guard
  (os error 4551) blocks the uv-managed CPython, the project `.venv`, and `uv run`'s build
  env. `pytest`/pymupdf/paddleocr are all unusable in-session. Audit was done with
  `pdftotext` (xpdf 4.06, on PATH) + a Node script (`C:\Dev\resources\audit\audit.mjs`).
  Consequence: the 2 JPG fixtures could not be OCR-checked; Python-side verification
  (the new AC3 test) could not be executed locally — it must run in CI or a working env.
- Audit result (pdftotext on all text-extractable docs): **every** `.expected.json` is
  fabricated, not just bank-statements. Details in spec.md › Actual.
- Precedent: ADE-9 already removed one duplicate bank-statement fixture whose expected
  values were invented; its comment in `src/tests/test_expected_fixtures.py` says to
  raise the count back "once a genuinely different bank statement with verified expected
  values is added" — i.e. the project already knows this class of defect.
- Introduced by commit `4c1c566` (2026-08-19, "SCRUM-479…500 — 9 sprint-7 bug fixes"),
  which added all 12 expected.json files in one sweep.
