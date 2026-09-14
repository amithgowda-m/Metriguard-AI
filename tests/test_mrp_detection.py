"""MRP detection: formats, ambiguity and the cases that must go to review."""

from __future__ import annotations

import pytest

from metriguard.core.enums import CheckResult as CR, DeclarationField as DF
from metriguard.interpretation.extractor import extract_declarations
from metriguard.interpretation.patterns import normalize_number


@pytest.mark.parametrize(
    "line,expected",
    [
        ("MRP Rs. 249.00", "₹249.00"),
        ("M.R.P. ₹ 1,299.50", "₹1,299.50"),
        ("Maximum Retail Price: INR 99", "₹99.00"),
        ("MRP: 45.50", "₹45.50"),
        ("Retail Sale Price Rs 2,499", "₹2,499.00"),
        ("Max. Retail Price ₹75.00", "₹75.00"),
    ],
)
def test_mrp_formats(pages_factory, line, expected):
    result = extract_declarations(pages_factory(["BRAND", line]))
    assert result.value_of(DF.RETAIL_SALE_PRICE) == expected


def test_inclusive_of_taxes_wording_is_detected(pages_factory):
    with_wording = extract_declarations(pages_factory([
        "BRAND", "MRP Rs. 249.00", "(inclusive of all taxes)",
    ]))
    assert with_wording.mrp_inclusive_of_taxes is True

    without = extract_declarations(pages_factory(["BRAND", "MRP Rs. 249.00"]))
    assert without.mrp_inclusive_of_taxes is False


def test_unit_sale_price_is_not_counted_as_a_second_mrp(pages_factory):
    """Regression: Rule 6(11) unit price once triggered the ambiguous-MRP rule."""
    result = extract_declarations(pages_factory([
        "BRAND",
        "Maximum Retail Price: Rs. 249.00",
        "(inclusive of all taxes)",
        "Unit Sale Price: Rs. 0.50 per g",
        "Net Quantity: 500 g",
    ]))
    assert result.value_of(DF.RETAIL_SALE_PRICE) == "₹249.00"
    assert result.value_of(DF.UNIT_SALE_PRICE) == "₹0.50 per g"
    assert len(result.price_candidates) == 1


def test_multiple_conflicting_prices_are_all_captured(pages_factory):
    result = extract_declarations(pages_factory([
        "BRAND", "MRP Rs. 249.00", "Rs. 199.00", "Rs. 299.00",
    ]))
    assert len(result.price_candidates) >= 2
    assert any("Multiple price-like values" in n for n in result.notes)


def test_labelled_mrp_beats_a_bare_currency_amount(pages_factory):
    """A bare 'Rs 99' must not outrank an explicitly labelled MRP."""
    result = extract_declarations(pages_factory([
        "BRAND", "Rs. 99.00", "Maximum Retail Price: Rs. 249.00",
    ]))
    assert result.value_of(DF.RETAIL_SALE_PRICE) == "₹249.00"


def test_ambiguous_mrp_goes_to_review_not_to_failure(pages_factory):
    """Several prices may be a revised or promotional price - not automatically
    a violation. The system must ask rather than assert."""
    from metriguard.compliance.validators import validate_mrp_unambiguous

    from .helpers import build_context

    ctx = build_context(pages_factory([
        "BRAND", "MRP Rs. 249.00", "Rs. 199.00", "Rs. 149.00",
    ]))
    outcome = validate_mrp_unambiguous(ctx)
    assert outcome.result is CR.REQUIRES_HUMAN_REVIEW
    assert outcome.result is not CR.FAIL


def test_missing_mrp_is_a_critical_failure(pages_factory):
    from metriguard.compliance.validators import validate_mrp_present

    from .helpers import build_context

    ctx = build_context(pages_factory(["BRAND", "Net Quantity: 200 g"]))
    outcome = validate_mrp_present(ctx)
    assert outcome.result is CR.FAIL
    assert outcome.detected == "Not found"


def test_foreign_currency_fails_but_absent_symbol_goes_to_review(pages_factory):
    from metriguard.compliance.validators import validate_mrp_currency

    from .helpers import build_context

    foreign = build_context(pages_factory(["BRAND", "MRP $ 25.00"]))
    assert validate_mrp_currency(foreign).result is CR.FAIL

    unmarked = build_context(pages_factory(["BRAND", "MRP: 249.00"]))
    assert validate_mrp_currency(unmarked).result is CR.REQUIRES_HUMAN_REVIEW


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("249.00", 249.0),
        ("1,299.50", 1299.5),
        ("1,20,000", 120000.0),
        ("O99", 99.0),          # OCR reads zero as the letter O
        ("l5.00", 15.0),        # OCR reads one as lowercase L
        ("", None),
        ("abc", None),
        ("1.2.3", None),
    ],
)
def test_number_normalisation_repairs_ocr_confusions(raw, expected):
    assert normalize_number(raw) == expected
