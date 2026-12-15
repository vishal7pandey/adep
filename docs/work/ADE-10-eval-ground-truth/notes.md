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
