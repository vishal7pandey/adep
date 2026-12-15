"""Unit tests for src/eval/fixture_check.py [ADE-10].

value_present() and check_fixture_grounding() are exercised against
synthetic text — no PDF parsing required.
"""

from __future__ import annotations

from src.eval.fixture_check import (
    check_fixture_grounding,
    fixture_status,
    value_present,
)
from src.eval.fixtures import ExpectedFixture


class TestValuePresent:
    def test_number_exact_and_formatted(self):
        text = "Total due: $1,250.00 on account"
        assert value_present(1250.00, text)
        assert value_present(1250, text)
        assert not value_present(1250.01, text, tolerance=0.005)

    def test_number_tolerance_boundary(self):
        text = "Amount: 100.00"
        assert value_present(100.004, text, tolerance=0.01)
        assert not value_present(100.02, text, tolerance=0.01)

    def test_number_thousands_separator(self):
        assert value_present(2450.55, "Opening Balance: 2,450.55")

    def test_empty_and_none_skipped(self):
        assert value_present("", "anything")
        assert value_present(None, "anything")
        assert value_present("   ", "anything")

    def test_string_case_and_whitespace(self):
        text = "Vendor:\n  CONTOSO   LTD.\nThanks"
        assert value_present("Contoso Ltd", text)

    def test_string_comma_insensitive_address(self):
        text = "service address: 123 9TH ST NW\n\nWASHINGTON DC 20012"
        assert value_present("123 9TH ST NW, WASHINGTON DC 20012", text)

    def test_string_not_found(self):
        assert not value_present("Acme Corp", "Vendor: Contoso Ltd")

    def test_iso_date_verbatim(self):
        assert value_present("2026-03-01", "Statement Period: 2026-03-01 to 2026-03-31")

    def test_us_date_normalized(self):
        assert value_present("2019-11-15", "INVOICE DATE: 11/15/2019")

    def test_month_name_date(self):
        assert value_present("2015-06-01", "Total amount due by Jun 1, 2015")
        assert value_present("2024-05-17", "Due Date:  May 17, 2024")

    def test_month_abbreviation(self):
        assert value_present("2024-03-25", "Billing Period: Mar 25, 2024 to Apr 23, 2024")
        assert value_present("2024-04-23", "Billing Period: Mar 25, 2024 to Apr 23, 2024")

    def test_two_digit_year(self):
        assert value_present("2010-07-17", "1. Pay Period End\n07/17/10")

    def test_les_range_and_ymmdd(self):
        text = "PAY DATE 240224\nPERIOD COVERED\n1-31 DEC 20"
        assert value_present("2024-02-24", text)
        assert value_present("2020-12-01", text)
        assert value_present("2020-12-31", text)

    def test_wrong_date_fails(self):
        assert not value_present("2024-01-01", "INVOICE DATE: 11/15/2019")

    def test_boolean(self):
        assert value_present(True, "enrolled: true")
        assert value_present(False, "late fee waived: false")
        assert not value_present(True, "no mention here")


class TestFixtureStatus:
    def _fixture(self, status: str, expected=None) -> ExpectedFixture:
        return ExpectedFixture(
            document_path="doc.pdf",
            definition_id="def-invoice",
            expected=expected or {},
            verification={"status": status},
        )

    def test_missing_status_reported(self):
        f = ExpectedFixture(document_path="d.pdf", definition_id="x")
        problems = check_fixture_grounding(f)
        assert problems and "verification.status" in problems[0]

    def test_unknown_status_reported(self):
        problems = check_fixture_grounding(self._fixture("bogus"))
        assert problems and "bogus" in problems[0]

    def test_pending_statuses_skip(self):
        for status in ("pending-ocr", "pending-manual"):
            assert check_fixture_grounding(self._fixture(status)) == []

    def test_not_applicable_requires_empty_expected(self):
        assert check_fixture_grounding(self._fixture("not-applicable")) == []
        problems = check_fixture_grounding(
            self._fixture("not-applicable", {"total": 1.0})
        )
        assert problems == ["not-applicable fixture must have empty 'expected'"]

    def test_verified_checks_values(self):
        f = ExpectedFixture(
            document_path="d.pdf",
            definition_id="def-invoice",
            expected={"total": 110.00, "vendor": "Contoso Ltd"},
            tolerances={"total": 0.01},
            verification={"status": "verified"},
        )
        ok = check_fixture_grounding(f, extract_text=lambda p: "TOTAL $110.00 CONTOSO LTD.")
        assert ok == []
        bad = check_fixture_grounding(f, extract_text=lambda p: "TOTAL $999.00")
        assert len(bad) == 2

    def test_extraction_failure_reported_not_raised(self):
        f = ExpectedFixture(
            document_path="missing.pdf",
            definition_id="def-invoice",
            expected={"total": 1.0},
            verification={"status": "verified"},
        )

        def boom(path):
            raise OSError("cannot open")

        problems = check_fixture_grounding(f, extract_text=boom)
        assert len(problems) == 1 and "could not extract text" in problems[0]

    def test_fixture_status_normalization(self):
        f = self._fixture(" Verified ")
        assert fixture_status(f) == "verified"
