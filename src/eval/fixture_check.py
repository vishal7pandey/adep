"""Grounding checks for ``.expected.json`` fixtures [ADE-10].

Verifies that a fixture's ``expected`` values actually appear in its source
document, so eval numbers are computed against real ground truth.

Each fixture must declare ``verification.status``:

- ``verified``         — values transcribed from the document; the grounding
                         check requires every expected value to be found in
                         the extracted text.
- ``pending-ocr``      — document needs OCR (e.g. scanned image); expected
                         values intentionally empty or unchecked.
- ``pending-manual``   — needs human transcription; same as above.
- ``not-applicable``   — document cannot produce these values (e.g. blank
                         template); ``expected`` must be empty.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from src.eval.fixtures import ExpectedFixture

VERIFICATION_STATUSES = frozenset(
    {"verified", "pending-ocr", "pending-manual", "not-applicable"}
)

_MONTHS = {
    m.lower(): i
    for i, m in enumerate(
        [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ],
        start=1,
    )
}
# Matches full month names and 3-letter abbreviations ("June"/"Jun", ...).
_MONTH_ALTS = "|".join(f"{m[:3]}(?:{m[3:]})?" for m in _MONTHS)
_MONTH_NAME = rf"(?:{_MONTH_ALTS})"

_NUM_TOKEN_RE = re.compile(r"-?\(?\$?\s?\d[\d,]*(?:\.\d+)?\)?%?")
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_US_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$")
_RANGE_MONTH_DATE_RE = re.compile(
    r"^(\d{1,2})-(\d{1,2})\s+([A-Za-z]{3,})\.?\s+(\d{2,4})$"
)  # e.g. DFAS LES "1-31 DEC 20"
_YYMMDD_RE = re.compile(r"^(\d{2})(\d{2})(\d{2})$")  # e.g. DFAS LES pay date "240224"
_MONTH_DATE_RES = (
    re.compile(rf"^({_MONTH_ALTS})\s+(\d{{1,2}}),?\s+(\d{{4}})$", re.IGNORECASE),
    re.compile(rf"^(\d{{1,2}})\s+({_MONTH_ALTS})\s+(\d{{4}})$", re.IGNORECASE),
)
_MONTH_DATE_SEARCH_RES = (
    re.compile(_MONTH_NAME + r"\s+\d{1,2},?\s+\d{4}", re.IGNORECASE),
    re.compile(r"\d{1,2}\s+" + _MONTH_NAME + r"\s+\d{4}", re.IGNORECASE),
)


def _month_num(name: str) -> int | None:
    name = name.lower()
    if name in _MONTHS:
        return _MONTHS[name]
    return next((i for full, i in _MONTHS.items() if full.startswith(name)), None)


def extract_document_text(document_path: str | Path) -> str:
    """Extract text from a PDF using PyMuPDF [ADE-10]."""
    try:
        import pymupdf
    except ImportError:  # PyMuPDF < 1.26 exposes only the `fitz` alias
        import fitz as pymupdf

    doc = pymupdf.open(str(document_path))
    try:
        return "\n".join(page.get_text() for page in doc)
    finally:
        doc.close()


def fixture_status(fixture: ExpectedFixture) -> str:
    """Return the fixture's declared verification status ('' if absent)."""
    return str(fixture.verification.get("status", "")).strip().lower()


def _normalize_text(text: str) -> str:
    # Commas are dropped so "123 9TH ST NW, WASHINGTON DC" matches a document
    # that wraps the address across lines; numbers are matched separately via
    # _numeric_tokens, so dropping commas here is safe.
    return re.sub(r"\s+", " ", text.replace(",", "")).strip().lower()


def _full_year(year: int) -> int:
    return 2000 + year if year < 100 else year


def _norm_num(token: str) -> float | None:
    t = (
        token.strip()
        .replace(",", "")
        .replace("$", "")
        .replace("(", "-")
        .replace(")", "")
        .replace("%", "")
    )
    try:
        return float(t)
    except ValueError:
        return None


def _numeric_tokens(text: str) -> list[float]:
    # Drop commas used as thousands separators before tokenizing.
    cleaned = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    values = []
    for m in _NUM_TOKEN_RE.finditer(cleaned):
        v = _norm_num(m.group(0))
        if v is not None:
            values.append(v)
    return values


def _candidate_dates(value: str) -> set[str]:
    """All ISO dates a string can represent (a range yields both endpoints)."""
    value = value.strip()
    m = _ISO_DATE_RE.match(value)
    if m:
        return {f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"}
    m = _US_DATE_RE.match(value)
    if m:
        month, day, year = int(m.group(1)), int(m.group(2)), _full_year(int(m.group(3)))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return {f"{year:04d}-{month:02d}-{day:02d}"}
        return set()
    m = _RANGE_MONTH_DATE_RE.match(value)
    if m:
        start_day, end_day = int(m.group(1)), int(m.group(2))
        month = _month_num(m.group(3))
        year = _full_year(int(m.group(4)))
        if month and 1 <= start_day <= end_day <= 31:
            return {f"{year:04d}-{month:02d}-{d:02d}" for d in (start_day, end_day)}
        return set()
    m = _YYMMDD_RE.match(value)
    if m:
        year, month, day = _full_year(int(m.group(1))), int(m.group(2)), int(m.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return {f"{year:04d}-{month:02d}-{day:02d}"}
    for pattern in _MONTH_DATE_RES:
        m = pattern.match(value)
        if m:
            groups = [g.lower() for g in m.groups()]
            if _month_num(groups[0]):  # "Month D, YYYY"
                month = _month_num(groups[0])
                day, year = int(groups[1]), int(groups[2])
            else:  # "D Month YYYY"
                day, month_name, year = int(groups[0]), groups[1], int(groups[2])
                month = _month_num(month_name)
            if month and 1 <= day <= 31:
                return {f"{year:04d}-{month:02d}-{day:02d}"}
    return set()


def _document_dates(text: str) -> set[str]:
    """All ISO-normalized dates found in the document text."""
    dates: set[str] = set()
    for m in re.finditer(
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"
        r"|\b\d{4}-\d{1,2}-\d{1,2}\b"
        r"|\b\d{6}\b"
        r"|\b\d{1,2}-\d{1,2}\s+[A-Za-z]{3,}\.?\s+\d{2,4}\b",
        text,
    ):
        dates.update(_candidate_dates(m.group(0)))
    for pattern in _MONTH_DATE_SEARCH_RES:
        for m in pattern.finditer(text):
            dates.update(_candidate_dates(m.group(0)))
    return dates


def _looks_like_date(value: str) -> bool:
    return bool(_candidate_dates(value))


def value_present(expected: Any, text: str, tolerance: float = 0.0) -> bool:
    """True if ``expected`` is grounded in ``text`` (raw document text).

    Matching rules [ADE-10]:
    - ``None`` / empty string: skipped (returns True — nothing to verify).
    - numbers: compared against every numeric token in the text within
      ``tolerance`` (thousands separators and currency symbols tolerated).
    - dates: any recognized date format is normalized to ISO on both sides.
    - other strings: case-insensitive substring match on whitespace-collapsed
      text; a string that parses as a date also accepts an ISO date match.
    """
    if expected is None:
        return True
    if isinstance(expected, str) and not expected.strip():
        return True

    if isinstance(expected, bool):
        return str(expected).lower() in _normalize_text(text)

    if isinstance(expected, (int, float)):
        target = float(expected)
        tol = tolerance if tolerance else 0.005
        return any(abs(v - target) <= tol for v in _numeric_tokens(text))

    expected_str = str(expected).strip()
    if _looks_like_date(expected_str):
        if _candidate_dates(expected_str) & _document_dates(text):
            return True
        # fall through to plain string match (e.g. "2024-03-15" appears verbatim)

    needle = _normalize_text(expected_str)
    return needle in _normalize_text(text)


def check_fixture_grounding(
    fixture: ExpectedFixture,
    *,
    extract_text: Callable[[str], str] | None = None,
) -> list[str]:
    """Return grounding problems for a fixture; empty list means grounded.

    Args:
        fixture: Loaded ExpectedFixture (document_path already resolved).
        extract_text: Injectable text extractor (path -> text). Defaults to
            PyMuPDF via :func:`extract_document_text`.
    """
    status = fixture_status(fixture)
    if status in {"pending-ocr", "pending-manual"}:
        return []
    if status == "not-applicable":
        if fixture.expected:
            return ["not-applicable fixture must have empty 'expected'"]
        return []
    if status != "verified":
        return [
            f"missing or invalid verification.status "
            f"(got {status!r}; expected one of {sorted(VERIFICATION_STATUSES)})"
        ]

    extractor = extract_text or extract_document_text
    try:
        text = extractor(fixture.document_path)
    except Exception as exc:  # noqa: BLE001 — report, don't crash the suite
        return [f"could not extract text from {fixture.document_path}: {exc}"]

    problems = []
    for field_name, expected in fixture.expected.items():
        tolerance = float(fixture.tolerances.get(field_name, 0.0) or 0.0)
        if not value_present(expected, text, tolerance):
            problems.append(f"{field_name}={expected!r} not found in document")
    return problems
