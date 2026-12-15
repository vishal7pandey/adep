"""Ground-truth verification for .expected.json fixtures [ADE-10].

Every fixture must declare ``verification.status`` and, when ``verified``,
every ``expected`` value must literally appear in the source document's
extracted text. This is the guard that would have caught the fabricated
fixtures fixed under ADE-10.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.eval.fixture_check import (
    VERIFICATION_STATUSES,
    check_fixture_grounding,
    extract_document_text,
    fixture_status,
)
from src.eval.fixtures import load_expected_fixtures

SAMPLE_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "sample-data"


@pytest.fixture(scope="module")
def all_fixtures():
    return load_expected_fixtures(SAMPLE_DATA_DIR)


def test_every_fixture_declares_verification_status(all_fixtures):
    for f in all_fixtures:
        status = fixture_status(f)
        assert status in VERIFICATION_STATUSES, (
            f"{Path(f.document_path).name}: verification.status={status!r} "
            f"not in {sorted(VERIFICATION_STATUSES)}"
        )


def test_fixture_statuses_cover_all_documents(all_fixtures):
    """AC2: every document is accounted for by its declared status."""
    statuses = {fixture_status(f) for f in all_fixtures}
    assert "verified" in statuses
    # Blank templates and pending-OCR scans are expected non-verified states.
    assert statuses <= VERIFICATION_STATUSES
    verified = [f for f in all_fixtures if fixture_status(f) == "verified"]
    # 11 PDFs total: 9 verified + 2 blank-template not-applicable; 2 JPGs pending-ocr.
    # (ADE-84 added a real filled SF1449 and a filled purchase order.)
    assert len(verified) == 9, f"expected 9 verified fixtures, got {len(verified)}"


def test_verified_fixture_values_appear_in_document(all_fixtures):
    """AC1: every expected value of a verified fixture is in the document."""
    failures = []
    for f in all_fixtures:
        if fixture_status(f) != "verified":
            continue
        problems = check_fixture_grounding(f, extract_text=extract_document_text)
        for p in problems:
            failures.append(f"{Path(f.document_path).name}: {p}")
    assert not failures, "Ground truth not found in documents:\n" + "\n".join(failures)


def test_not_applicable_fixtures_have_empty_expected(all_fixtures):
    for f in all_fixtures:
        if fixture_status(f) == "not-applicable":
            assert not f.expected, (
                f"{Path(f.document_path).name}: not-applicable fixture "
                "must have empty expected"
            )
