"""Tests for the OCR repair layer, reliability gate, fix-it simulator,
risk targeting and the real-world dataset helpers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from metriguard.compliance.remediation import (
    compute_unit_sale_price, draft_declaration_block, render_draft_png, simulate,
)
from metriguard.compliance.risk import band, risk_table
from metriguard.core.enums import CheckResult as CR, ComplianceVerdict, ImageCategory
from metriguard.dataset.off_dataset import (
    PANEL_DECLARATION, PANEL_NUTRITION, PANEL_UNREADABLE, brand_found, classify_panel,
    parse_quantity, quantity_matches,
)
from metriguard.perception.ocr_correction import correct_line, text_plausibility
from metriguard.pipeline import UploadedImage, run_inspection


# --------------------------------------------------------------------------- #
# Domain OCR repair
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("(inclusive ₹fall taxes)", "(inclusive of all taxes)"),
        ("Net Quantiw: 500 g", "Net Quantity: 500 g"),
        ("PI₹t 14, MIDC Industrial Estate", "Plot 14, MIDC Industrial Estate"),
        ("CountG ofodgin: |ndia", "Country of origin: India"),
        ("Consumercare: 1800-123-4567", "Consumer care: 1800-123-4567"),
        ("12 months from date ofpackaging", "12 months from date of packaging"),
        ("Imp0rted by: Alpine Gourmet", "Imported by: Alpine Gourmet"),
        ("Manufactured by: Nutriwave Foods Pu Ltd", "Manufactured by: Nutriwave Foods Pvt Ltd"),
        ("PureGlow Cosmetics PH Ltd", "PureGlow Cosmetics Pvt Ltd"),
    ],
)
def test_ocr_repair_fixes_known_misreadings(raw, expected):
    assert correct_line(raw).text == expected


@pytest.mark.parametrize(
    "text",
    [
        "Ingredients: Rice flour, corn, edible vegetable oil",
        "Maximum Retail Price: Rs. 249.00",
        "MRP ₹399.00",
        "Parle Products Pvt Ltd, Mumbai",
        "Hindustan Unilever Limited, Mumbai",
        "Made in Thailand",
        "Mfg Date: 03/2026",
    ],
)
def test_ocr_repair_never_rewrites_valid_text(text):
    assert correct_line(text).text == text


def test_plausibility_separates_text_from_noise():
    clean = ["NUTRIWAVE OATS", "Generic Name: Rolled Oats", "Net Quantity: 500 g"]
    noise = ["(₹Tx- r- +-1HqHnb,-a", "' ''w w -v - -", "-fr '' @4", "jw,-, s ,"]
    assert text_plausibility(clean) > 0.8
    assert text_plausibility(noise) < 0.45
    assert text_plausibility([]) == 0.0


# --------------------------------------------------------------------------- #
# Reliability gate
# --------------------------------------------------------------------------- #
def test_reliability_gate_refuses_to_accuse_on_noise(ocr_engine):
    rng = np.random.default_rng(7)
    noise = (rng.random((420, 420, 3)) * 255).astype(np.uint8)
    import cv2

    ok, buf = cv2.imencode(".png", noise)
    assert ok
    outcome = run_inspection(
        [UploadedImage("noise.png", buf.tobytes(), ImageCategory.FRONT)], ocr_engine=ocr_engine
    )
    assert outcome.reliability_gate_tripped
    assert outcome.verdict is ComplianceVerdict.INCONCLUSIVE
    assert outcome.engine_result.failures == [], "no FAIL may survive the gate"


def test_clean_label_passes_the_gate(ocr_engine, scenarios):
    s = scenarios[0]
    outcome = run_inspection(
        [UploadedImage(n, d, c) for n, c, d in s.images], ocr_engine=ocr_engine
    )
    assert not outcome.reliability_gate_tripped
    assert outcome.reliability >= 0.75


# --------------------------------------------------------------------------- #
# Fix-it simulator
# --------------------------------------------------------------------------- #
def test_fixing_every_finding_raises_score(ocr_engine, scenarios):
    s = scenarios[1]   # missing declarations
    outcome = run_inspection(
        [UploadedImage(n, d, c) for n, c, d in s.images], ocr_engine=ocr_engine
    )
    fixed = {e.rule_id for e in outcome.engine_result.findings}
    projected = simulate(outcome, fixed)
    assert projected.overall > outcome.score.overall + 20
    assert projected.verdict is not ComplianceVerdict.NON_COMPLIANT
    # The recorded outcome itself is untouched.
    assert outcome.engine_result.failures


def test_draft_block_marks_placeholders_and_renders(ocr_engine, scenarios):
    s = scenarios[1]
    outcome = run_inspection(
        [UploadedImage(n, d, c) for n, c, d in s.images], ocr_engine=ocr_engine
    )
    draft = draft_declaration_block(outcome, {})
    assert any(line.source == "placeholder" for line in draft)
    png = render_draft_png(draft)
    assert png.startswith(b"\x89PNG")


@pytest.mark.parametrize(
    "mrp, qty, expected",
    [
        ("₹249.00", "500 g", "₹0.50 per g"),
        ("Rs. 450", "2 kg", "₹225.00 per kg"),
        ("₹99", "200 ml", "₹0.49 per ml"),
        ("₹120", "6 N", "₹20.00 per unit"),
        ("", "500 g", ""),
    ],
)
def test_unit_sale_price(mrp, qty, expected):
    assert compute_unit_sale_price(mrp, qty) == expected


# --------------------------------------------------------------------------- #
# Risk targeting
# --------------------------------------------------------------------------- #
def test_risk_table_ranks_repeat_offender_first():
    now = pd.Timestamp.now()
    insp = pd.DataFrame({
        "id": [1, 2, 3], "compliance_score": [30.0, 35.0, 95.0],
        "created_at": [now, now, now], "is_demo": [False] * 3,
        "manufacturer": ["Bad Co", "Bad Co", "Good Co"], "brand_name": ["", "", ""],
    })
    viol = pd.DataFrame({
        "inspection_id": [1, 2, 1], "rule_id": ["LM-PC-009", "LM-PC-009", "LM-PC-013"],
        "severity": ["CRITICAL", "CRITICAL", "HIGH"], "created_at": [now] * 3,
        "manufacturer": ["Bad Co"] * 3, "brand_name": [""] * 3,
    })
    table = risk_table(insp, viol)
    assert table.iloc[0]["entity"] == "Bad Co"
    assert "LM-PC-009" in table.iloc[0]["repeat_rules"]
    assert table.iloc[0]["risk_band"] in {"High", "Elevated"}
    assert table.iloc[-1]["risk_band"] == "Low"
    assert band(10) == "Low" and band(75) == "High"


# --------------------------------------------------------------------------- #
# Dataset helpers
# --------------------------------------------------------------------------- #
def test_quantity_parsing_and_matching():
    assert parse_quantity("52.5 g") == (52.5, "g")
    assert parse_quantity("1 kg") == (1000.0, "g")
    assert parse_quantity("45gm") == (45.0, "g")
    assert parse_quantity("75") is None
    assert quantity_matches("1000 g", "1 kg") is True
    assert quantity_matches("250 ml", "250 ml") is True
    assert quantity_matches("200 g", "250 g") is False
    assert quantity_matches("200 g", "") is None


def test_brand_and_panel_detection():
    assert brand_found("PARLE\nGlucose biscuits", "Parle") is True
    assert brand_found("Some other text", "Britannia") is False
    decl = "MRP Rs 10 incl. of all taxes\nNet Wt 50 g\nMfd by XYZ Foods\nBest before 6 months"
    assert classify_panel(decl, 0.95) == PANEL_DECLARATION
    nutr = "Nutrition information per 100 g\nEnergy 450 kcal\nProtein 7 g\nTotal Fat 18 g"
    assert classify_panel(nutr, 0.95) == PANEL_NUTRITION
    assert classify_panel("@#!", 0.1) == PANEL_UNREADABLE
