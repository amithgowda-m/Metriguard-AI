"""Rule engine: ruleset integrity, applicability and deterministic validation."""

from __future__ import annotations

import pytest

from metriguard.compliance.engine import evaluate, get_rule, load_ruleset
from metriguard.compliance.validators import VALIDATORS
from metriguard.core.enums import Applicability, CheckResult as CR, Severity

from .helpers import build_context

COMPLIANT = [
    "NUTRIWAVE OATS",
    "Generic Name: Rolled Oats",
    "Net Quantity: 500 g",
    "Maximum Retail Price: Rs. 249.00",
    "(inclusive of all taxes)",
    "Unit Sale Price: Rs. 0.50 per g",
    "Manufactured by: NutriWave Foods Pvt Ltd",
    "Plot 14, MIDC Industrial Estate, Pune, Maharashtra 411019",
    "Mfg Date: 03/2026",
    "Best Before: 12 months from date of packaging",
    "Consumer Care: care@nutriwave.in | 1800-123-4567",
    "Country of Origin: India",
    "Ingredients: Rolled oats. Nutrition Information per 100 g.",
]


# --------------------------------------------------------------------------- #
# Ruleset integrity
# --------------------------------------------------------------------------- #
def test_ruleset_loads_with_expected_metadata():
    ruleset = load_ruleset()
    assert ruleset["ruleset_id"] == "LMPC-2011"
    assert ruleset["version"]
    assert ruleset["statute"].startswith("Legal Metrology Act, 2009")
    assert len(ruleset["rules"]) >= 20


def test_every_rule_carries_the_mandated_fields():
    """Section 7 of the brief: no rule without provenance."""
    required = (
        "rule_id", "legal_reference", "title", "requirement",
        "applicability", "validator", "severity", "source", "version",
    )
    for rule in load_ruleset()["rules"]:
        for key in required:
            assert rule.get(key), f"{rule.get('rule_id')} is missing '{key}'"


def test_every_rule_has_a_registered_validator():
    """A rule without a validator silently stops being enforced."""
    for rule in load_ruleset()["rules"]:
        assert rule["validator"] in VALIDATORS, (
            f"{rule['rule_id']} references unknown validator {rule['validator']}"
        )


def test_rule_ids_are_unique():
    ids = [r["rule_id"] for r in load_ruleset()["rules"]]
    assert len(ids) == len(set(ids))


def test_severities_are_valid_members():
    for rule in load_ruleset()["rules"]:
        assert rule["severity"] in Severity.__members__


def test_rules_cite_the_lmpc_rules():
    for rule in load_ruleset()["rules"]:
        assert "Rule" in rule["legal_reference"], rule["rule_id"]
        assert "LMPC" in rule["legal_reference"] or "2011" in rule["legal_reference"]


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #
def test_compliant_label_produces_no_failures(pages_factory):
    result = evaluate(build_context(pages_factory(COMPLIANT)))
    assert result.failures == [], [
        (e.rule_id, e.outcome.reason) for e in result.failures
    ]
    assert result.errors == []


def test_missing_declarations_produce_targeted_failures(pages_factory):
    result = evaluate(build_context(pages_factory([
        "CRISPO SNACK MIX",
        "Generic Name: Extruded Snack Mix",
        "Net Quantity: 200 g",
        "Ingredients: Rice flour, corn, edible vegetable oil, spices, salt",
        "Nutrition Information per 100 g: Energy 512 kcal",
    ])))

    failed = {e.rule_id for e in result.failures}
    assert "LM-PC-009" in failed, "missing MRP must fail Rule 6(1)(e)"
    assert "LM-PC-013" in failed, "missing consumer care must fail Rule 6(2)"
    assert "LM-PC-007" in failed, "missing manufacture date must fail Rule 6(1)(d)"


def test_critical_severity_is_assigned_to_missing_mrp(pages_factory):
    result = evaluate(build_context(pages_factory(["BRAND", "Net Quantity: 200 g"])))
    mrp = next(e for e in result.evaluations if e.rule_id == "LM-PC-009")
    assert mrp.result is CR.FAIL
    assert mrp.severity is Severity.CRITICAL


# --------------------------------------------------------------------------- #
# Applicability
# --------------------------------------------------------------------------- #
def test_import_rules_do_not_apply_to_domestic_products(pages_factory):
    result = evaluate(build_context(pages_factory(COMPLIANT)))

    for rule_id in ("LM-PC-002", "LM-PC-003"):
        check = next(e for e in result.evaluations if e.rule_id == rule_id)
        assert check.applicability is Applicability.NOT_APPLICABLE
        assert check.result is CR.NOT_APPLICABLE


def test_import_rules_apply_and_pass_for_imported_products(pages_factory):
    result = evaluate(build_context(pages_factory([
        "ALPINE SWISS WAFERS",
        "Generic Name: Filled Wafer Biscuits",
        "Net Quantity: 300 g",
        "Maximum Retail Price: Rs. 899.00",
        "(inclusive of all taxes)",
        "Unit Sale Price: Rs. 3.00 per g",
        "Imported by: Continental Gourmet Imports Pvt Ltd",
        "Warehouse 22, Andheri East, Mumbai, Maharashtra 400059",
        "Country of Origin: Switzerland",
        "Mfg Date: 01/2026",
        "Best Before: 08/2027",
        "Consumer Care: support@cgimports.in | 1800-777-2020",
        "Ingredients: Wheat flour. Nutrition Information per 100 g.",
    ])))

    for rule_id in ("LM-PC-002", "LM-PC-003"):
        check = next(e for e in result.evaluations if e.rule_id == rule_id)
        assert check.applicability is Applicability.CONDITIONAL
        assert check.result is CR.PASS


def test_imported_package_does_not_double_fail_manufacturer_and_importer(pages_factory):
    """Rule 6(1)(a) is satisfied by the importer for an imported package."""
    result = evaluate(build_context(pages_factory([
        "ALPINE SWISS WAFERS",
        "Net Quantity: 300 g",
        "Maximum Retail Price: Rs. 899.00",
        "Imported by: Continental Gourmet Imports Pvt Ltd",
        "Warehouse 22, Andheri East, Mumbai, Maharashtra 400059",
        "Country of Origin: Switzerland",
    ])))
    manufacturer = next(e for e in result.evaluations if e.rule_id == "LM-PC-001")
    assert manufacturer.result is CR.PASS


def test_ecommerce_rules_do_not_apply_without_a_listing(pages_factory):
    result = evaluate(build_context(pages_factory(COMPLIANT)))
    for rule_id in ("LM-PC-021", "LM-PC-022"):
        check = next(e for e in result.evaluations if e.rule_id == rule_id)
        assert check.result is CR.NOT_APPLICABLE


def test_unclassifiable_product_defers_rather_than_guessing(pages_factory):
    """Where applicability cannot be determined, the answer is HUMAN REVIEW."""
    result = evaluate(build_context(pages_factory([
        "XQZ", "Net Quantity: 100 g", "MRP Rs. 50.00",
    ])))
    best_before = next(e for e in result.evaluations if e.rule_id == "LM-PC-008")
    assert best_before.applicability is Applicability.HUMAN_REVIEW
    assert best_before.result is CR.REQUIRES_HUMAN_REVIEW


# --------------------------------------------------------------------------- #
# Honesty guarantees
# --------------------------------------------------------------------------- #
def test_font_size_defers_when_no_calibration_is_supplied(pages_factory):
    """Pixels are not millimetres. The system must say so."""
    result = evaluate(build_context(pages_factory(COMPLIANT), is_calibrated=False))
    font = next(e for e in result.evaluations if e.rule_id == "LM-PC-015")

    assert font.result is CR.REQUIRES_HUMAN_REVIEW
    assert font.result is not CR.FAIL
    assert "cannot be reliably determined" in font.outcome.reason
    assert font.outcome.details.get("calibrated") is False


def test_a_broken_rule_does_not_abort_the_inspection(pages_factory, monkeypatch):
    """One exploding validator must not take the whole evaluation down."""
    def explode(ctx):
        raise RuntimeError("simulated validator failure")

    monkeypatch.setitem(VALIDATORS, "validate_mrp_present", explode)
    result = evaluate(build_context(pages_factory(COMPLIANT)))

    assert result.errors, "the failure should be reported"
    mrp = next(e for e in result.evaluations if e.rule_id == "LM-PC-009")
    assert mrp.result is CR.REQUIRES_HUMAN_REVIEW
    # Every other rule still evaluated.
    assert len(result.evaluations) == len(load_ruleset()["rules"])


def test_findings_are_ordered_most_severe_first(pages_factory):
    result = evaluate(build_context(pages_factory([
        "BRAND", "Net Quantity: 200 g", "Ingredients: flour",
    ])))
    ranks = [e.severity.rank for e in result.findings]
    assert ranks == sorted(ranks)


def test_get_rule_returns_none_for_unknown_ids():
    assert get_rule("LM-PC-999") is None
    assert get_rule("LM-PC-001")["title"]
