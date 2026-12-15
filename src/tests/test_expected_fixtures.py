"""Tests for labeled .expected.json fixtures [SCRUM-408].

Verifies that:
- Fixtures load via load_expected_fixtures()
- All fixture files are valid JSON with required keys
- Document paths point to existing files
- Definition IDs match known prebuilt definitions
- Template fields are represented in expected values
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.eval.fixtures import ExpectedFixture, load_expected_fixtures


SAMPLE_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "sample-data"


# Prebuilt definition IDs from src/definitions/prebuilt.py
KNOWN_DEFINITION_IDS = {
    "def-invoice",
    "def-trade-finance-scrutiny",
    "def-boq-estimator",
    "def-compliance-audit",
    "def-commercial-lease",
    "def-commodity-trade",
    "def-metallurgical-assay",
    "def-medical-claim",
    "def-store-audit",
    "def-thermal-receipt",
    "def-ad-buy",
    "def-utility-bill",
    "def-bank-statement",
    "def-purchase-order",
    "def-purchase-order-sf1449",
    "def-packing-list",
    "def-packing-list-travel",
    "def-w2-tax-form",
    "def-pay-stub",
    "def-insurance-policy",
    "def-pnid-to-dexpi",
}


# Expected fixture count per type (minimum)
EXPECTED_TYPES = {
    "invoices": 4,
    # Lowered from 2 to 1 in ADE-9: the second statement was a byte-identical copy of the first PDF with
    # invented expected values, so it added no coverage. Raise back to 2 (ADE-10) once a genuinely
    # different bank statement with verified expected values is added.
    "bank-statements": 1,
    "utility-bills": 2,
    "purchase-order": 2,
    "pay-stub": 2,
}


class TestFixtureLoading:
    """Verify fixtures load correctly via load_expected_fixtures [SCRUM-408]."""

    def test_fixtures_exist(self):
        """At least 10 .expected.json files should exist across 5 types."""
        all_files = list(SAMPLE_DATA_DIR.rglob("*.expected.json"))
        assert len(all_files) >= 10, f"Expected >= 10 fixture files, found {len(all_files)}"

    def test_load_all_fixtures(self):
        """load_expected_fixtures should return all fixtures from sample-data/."""
        fixtures = load_expected_fixtures(SAMPLE_DATA_DIR)
        assert len(fixtures) >= 10, f"Expected >= 10 fixtures, got {len(fixtures)}"

    def test_fixtures_per_type(self):
        """Each expected type folder should have the minimum fixture count."""
        for folder, min_count in EXPECTED_TYPES.items():
            files = list((SAMPLE_DATA_DIR / folder).glob("*.expected.json"))
            assert len(files) >= min_count, (
                f"{folder}/ has {len(files)} fixtures, expected >= {min_count}"
            )


class TestFixtureValidity:
    """Each loaded fixture should have valid structure [SCRUM-408]."""

    @pytest.fixture(scope="class")
    def all_fixtures(self) -> list[ExpectedFixture]:
        return load_expected_fixtures(SAMPLE_DATA_DIR)

    def test_all_have_definition_id(self, all_fixtures: list[ExpectedFixture]):
        for f in all_fixtures:
            assert f.definition_id, f"Fixture for {f.document_path} has no definition_id"

    def test_definition_ids_are_known(self, all_fixtures: list[ExpectedFixture]):
        for f in all_fixtures:
            assert f.definition_id in KNOWN_DEFINITION_IDS, (
                f"Fixture {f.document_path} has unknown definition_id: {f.definition_id}"
            )

    def test_all_have_expected_values(self, all_fixtures: list[ExpectedFixture]):
        # ADE-10: fixtures whose document cannot yield values (blank templates,
        # pending OCR) declare verification.status and may have empty expected.
        exempt = {"not-applicable", "pending-ocr", "pending-manual"}
        for f in all_fixtures:
            status = str(f.verification.get("status", "")).strip().lower()
            if status in exempt:
                continue
            assert len(f.expected) > 0, f"Fixture {f.document_path} has empty expected values"

    def test_document_paths_exist(self, all_fixtures: list[ExpectedFixture]):
        for f in all_fixtures:
            doc_path = Path(f.document_path)
            assert doc_path.exists(), f"Document does not exist: {f.document_path}"

    def test_all_have_document_field(self, all_fixtures: list[ExpectedFixture]):
        """Each fixture should have a non-empty document path."""
        for f in all_fixtures:
            assert f.document_path, "Fixture has empty document_path"


class TestFixtureContent:
    """Verify fixture content is schema-valid [SCRUM-408, relaxed per ADE-10 AC3].

    ADE-10: fixtures now contain only fields the document actually shows, so
    per-type *field-name* mandates were replaced by schema checks — required
    keys, types, tolerances for every numeric field, and per-type coverage
    counts. Field-name coverage lives in the grounding test
    (test_expected_fixture_values.py) which proves values appear in documents.
    """

    @pytest.fixture(scope="class")
    def all_fixtures(self) -> list[ExpectedFixture]:
        return load_expected_fixtures(SAMPLE_DATA_DIR)

    @staticmethod
    def _with_expected(fixtures: list[ExpectedFixture]) -> list[ExpectedFixture]:
        """Only fixtures that actually declare expected values [ADE-10]."""
        return [f for f in fixtures if f.expected]

    # Minimum number of fixtures *with expected values* per definition type.
    # Purchase-order documents are blank templates (not-applicable, ADE-10/84).
    MIN_TYPED_WITH_VALUES = {
        "def-invoice": 2,       # 2 verified PDFs; 2 JPGs pending-ocr (ADE-83)
        "def-bank-statement": 1,
        "def-utility-bill": 2,
        "def-pay-stub": 2,
    }

    def test_typed_fixtures_have_values(self, all_fixtures: list[ExpectedFixture]):
        for definition_id, minimum in self.MIN_TYPED_WITH_VALUES.items():
            typed = [f for f in all_fixtures if f.definition_id == definition_id]
            with_values = self._with_expected(typed)
            assert len(with_values) >= minimum, (
                f"{definition_id}: {len(with_values)} fixtures with expected "
                f"values, expected >= {minimum}"
            )

    def test_purchase_order_documents_exist(self, all_fixtures: list[ExpectedFixture]):
        """Both PO documents are blank templates — present but not-applicable."""
        po = [
            f
            for f in all_fixtures
            if f.definition_id in ("def-purchase-order", "def-purchase-order-sf1449")
        ]
        assert len(po) >= 2

    def test_expected_is_nonempty_dict_of_scalars(
        self, all_fixtures: list[ExpectedFixture]
    ):
        for f in all_fixtures:
            assert isinstance(f.expected, dict)
            for name, value in f.expected.items():
                assert isinstance(name, str) and name
                assert value is None or isinstance(value, (str, int, float, bool))

    def test_all_numeric_fields_have_tolerances(self, all_fixtures: list[ExpectedFixture]):
        """Every numeric expected value needs a declared tolerance [ADE-10]."""
        for f in all_fixtures:
            for name, value in f.expected.items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    assert name in f.tolerances, (
                        f"Fixture {f.document_path} has numeric field "
                        f"'{name}'={value} but no tolerance"
                    )


class TestBenchmarkSuiteWithRealFixtures:
    """Verify the benchmark suite can discover and use the real fixtures [SCRUM-408]."""

    def test_load_fixtures_from_invoices_dir(self):
        """load_expected_fixtures should find fixtures in invoices/ subfolder."""
        fixtures = load_expected_fixtures(SAMPLE_DATA_DIR / "invoices")
        assert len(fixtures) >= 4
        for f in fixtures:
            assert f.definition_id == "def-invoice"

    def test_load_fixtures_from_bank_statements_dir(self):
        fixtures = load_expected_fixtures(SAMPLE_DATA_DIR / "bank-statements")
        assert len(fixtures) >= 1  # was 2; see ADE-9 / ADE-10 (the second one was a duplicate)
        for f in fixtures:
            assert f.definition_id == "def-bank-statement"

    def test_load_fixtures_from_utility_bills_dir(self):
        fixtures = load_expected_fixtures(SAMPLE_DATA_DIR / "utility-bills")
        assert len(fixtures) >= 2
        for f in fixtures:
            assert f.definition_id == "def-utility-bill"

    def test_load_fixtures_from_purchase_order_dir(self):
        fixtures = load_expected_fixtures(SAMPLE_DATA_DIR / "purchase-order")
        assert len(fixtures) >= 2

    def test_load_fixtures_from_pay_stub_dir(self):
        fixtures = load_expected_fixtures(SAMPLE_DATA_DIR / "pay-stub")
        assert len(fixtures) >= 2
        for f in fixtures:
            assert f.definition_id == "def-pay-stub"

    def test_benchmark_suite_can_load_all_fixture_types(self):
        """The benchmark suite's run_benchmark_suite should be able to load fixtures
        from each subfolder without errors."""
        from src.eval.benchmark_suite import run_benchmark_suite

        # We don't run the suite (requires credentials), but we verify
        # that load_expected_fixtures works for each type
        for folder in EXPECTED_TYPES:
            fixtures = load_expected_fixtures(SAMPLE_DATA_DIR / folder)
            assert len(fixtures) > 0, f"No fixtures found in {folder}/"
