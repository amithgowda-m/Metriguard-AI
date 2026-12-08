"""Fix-it simulator: what-if scoring and drafted corrective wording.

Inspection tools usually stop at "here is what is wrong". For a manufacturer
(or an inspector issuing an advisory) the useful next question is *what exactly
must change, and would that be enough?* This module answers it without ever
touching the legal engine:

* :func:`simulate` re-scores an inspection assuming a chosen set of findings
  were remedied, using the same published scoring methodology.
* :func:`suggest_fix` returns concrete corrective wording for a finding.
* :func:`draft_declaration_block` assembles a complete declaration panel from
  the values that already passed plus templated placeholders for the rest -
  including a unit sale price computed from the detected MRP and quantity.
* :func:`render_draft_png` renders that draft as a label-style image.

Everything here is advisory and clearly marked as a draft; it never changes
the recorded findings.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, replace

from ..core.enums import CheckResult as CR, DeclarationField as DF
from ..interpretation.patterns import canonical_unit, normalize_number
from .scoring import ScoreBreakdown, compute_score

#: Corrective wording templates per declaration (⟨…⟩ marks a value to supply).
TEMPLATES: dict[DF, str] = {
    DF.MANUFACTURER_NAME: "Manufactured by: ⟨Company name⟩, ⟨complete postal address with PIN⟩",
    DF.MANUFACTURER_ADDRESS: "⟨Complete postal address of the manufacturer, with PIN code⟩",
    DF.PACKER_NAME: "Packed by: ⟨Packer name⟩, ⟨complete postal address with PIN⟩",
    DF.IMPORTER_NAME: "Imported by: ⟨Importer name⟩, ⟨complete postal address with PIN⟩",
    DF.IMPORTER_ADDRESS: "⟨Complete postal address of the importer, with PIN code⟩",
    DF.COUNTRY_OF_ORIGIN: "Country of origin: ⟨Country⟩",
    DF.GENERIC_NAME: "Generic name: ⟨common or generic name of the commodity⟩",
    DF.NET_QUANTITY: "Net Quantity: ⟨number⟩ ⟨g | kg | ml | L | N⟩",
    DF.RETAIL_SALE_PRICE: "MRP ₹⟨amount⟩ (Inclusive of all taxes)",
    DF.UNIT_SALE_PRICE: "Unit sale price: ₹⟨amount⟩ per ⟨g | kg | ml | L | unit⟩",
    DF.MANUFACTURE_DATE: "Mfd: ⟨MM/YYYY⟩",
    DF.PACKING_DATE: "Pkd: ⟨MM/YYYY⟩",
    DF.IMPORT_DATE: "Month and year of import: ⟨MM/YYYY⟩",
    DF.BEST_BEFORE: "Best before: ⟨DD/MM/YYYY⟩ (or 'Use by')",
    DF.CONSUMER_CARE: (
        "Consumer care: ⟨name/designation⟩, ⟨address⟩, Tel: ⟨number⟩, Email: ⟨email⟩"
    ),
}

#: Order of lines in a drafted declaration block (Rule 6(1) sequence).
BLOCK_ORDER: tuple[DF, ...] = (
    DF.GENERIC_NAME, DF.NET_QUANTITY, DF.RETAIL_SALE_PRICE, DF.UNIT_SALE_PRICE,
    DF.MANUFACTURER_NAME, DF.PACKER_NAME, DF.IMPORTER_NAME, DF.COUNTRY_OF_ORIGIN,
    DF.MANUFACTURE_DATE, DF.PACKING_DATE, DF.BEST_BEFORE, DF.CONSUMER_CARE,
)

#: Line prefixes used when re-using an already-valid detected value.
_PREFIX = {
    DF.GENERIC_NAME: "Generic name: ",
    DF.NET_QUANTITY: "Net Quantity: ",
    DF.RETAIL_SALE_PRICE: "MRP ",
    DF.UNIT_SALE_PRICE: "Unit sale price: ",
    DF.MANUFACTURER_NAME: "Manufactured by: ",
    DF.PACKER_NAME: "Packed by: ",
    DF.IMPORTER_NAME: "Imported by: ",
    DF.COUNTRY_OF_ORIGIN: "Country of origin: ",
    DF.MANUFACTURE_DATE: "Mfd: ",
    DF.PACKING_DATE: "Pkd: ",
    DF.BEST_BEFORE: "Best before: ",
    DF.CONSUMER_CARE: "Consumer care: ",
}


# --------------------------------------------------------------------------- #
# What-if scoring
# --------------------------------------------------------------------------- #
def simulate(outcome, fixed_rule_ids: set[str]) -> ScoreBreakdown:
    """Score the inspection as if every rule in ``fixed_rule_ids`` now passed."""
    evaluations = []
    for ev in outcome.engine_result.evaluations:
        if ev.rule_id in fixed_rule_ids and ev.result in (
            CR.FAIL, CR.REQUIRES_HUMAN_REVIEW, CR.WARNING,
        ):
            ev = replace(ev, outcome=replace(ev.outcome, result=CR.PASS))
        evaluations.append(ev)

    readability = outcome.readability.score if outcome.readability else 100.0
    readability_rules = {"LM-PC-015", "LM-PC-016", "LM-PC-017", "LM-PC-018", "LM-PC-019"}
    if fixed_rule_ids & readability_rules:
        # A re-printed, legible label would lift the machine readability signal.
        readability = max(readability, 85.0)
    consistency = outcome.comparison.consistency_score if outcome.comparison else None
    if consistency is not None and fixed_rule_ids & {"LM-PC-021", "LM-PC-022"}:
        consistency = 100.0
    return compute_score(evaluations, readability_score=readability,
                         consistency_score=consistency)


def score_gains(outcome) -> list[tuple[str, float]]:
    """Points gained by fixing each finding on its own, largest first."""
    base = outcome.score.overall
    gains = []
    for ev in outcome.engine_result.findings:
        gains.append((ev.rule_id, round(simulate(outcome, {ev.rule_id}).overall - base, 1)))
    return sorted(gains, key=lambda kv: kv[1], reverse=True)


# --------------------------------------------------------------------------- #
# Corrective wording
# --------------------------------------------------------------------------- #
def compute_unit_sale_price(mrp_text: str, quantity_text: str) -> str:
    """Unit sale price from MRP and net quantity.

    Packages above 1 kg / 1 L are priced per kg / per L, smaller ones per g /
    per ml, and counted goods per unit. Returns "" if either value is unusable.
    """
    import re

    amount_match = re.search(r"\d[\d,]*(?:\.\d+)?", mrp_text or "")
    mrp = normalize_number(amount_match.group(0)) if amount_match else None
    m = re.search(r"(\d+(?:\.\d+)?)\s*([a-zA-Z]+)", quantity_text or "")
    if not mrp or not m:
        return ""
    amount = float(m.group(1))
    unit = canonical_unit(m.group(2))
    if not amount or unit is None:
        return ""
    base = {"g": ("g", 1), "kg": ("g", 1000), "mg": ("g", 0.001),
            "ml": ("ml", 1), "l": ("ml", 1000), "n": ("unit", 1)}.get(unit)
    if base is None:
        return ""
    base_unit, factor = base
    qty = amount * factor
    if base_unit == "unit":
        return f"₹{mrp / qty:.2f} per unit"
    if qty > 1000:
        big = "kg" if base_unit == "g" else "L"
        return f"₹{mrp / (qty / 1000):.2f} per {big}"
    return f"₹{mrp / qty:.2f} per {base_unit}"


def suggest_fix(ev, outcome) -> str:
    """Concrete corrective wording for one finding."""
    field = ev.outcome.field
    ext = outcome.extraction
    if field is DF.UNIT_SALE_PRICE:
        usp = compute_unit_sale_price(
            ext.value_of(DF.RETAIL_SALE_PRICE), ext.value_of(DF.NET_QUANTITY)
        )
        if usp:
            return f"Unit sale price: {usp}  (computed from the detected MRP and net quantity)"
    if ev.rule_id == "LM-PC-010":
        mrp = ext.value_of(DF.RETAIL_SALE_PRICE) or "₹⟨amount⟩"
        return f"MRP {mrp} (Inclusive of all taxes)"
    if field in TEMPLATES:
        return TEMPLATES[field]
    return ev.rule.get("recommended_action", "") or "See the rule requirement."


@dataclass
class DraftLine:
    field: DF
    text: str
    source: str      # "detected" | "computed" | "placeholder"


def draft_declaration_block(outcome, check_by_field: dict[str, CR]) -> list[DraftLine]:
    """Assemble a complete declaration panel draft."""
    ext = outcome.extraction
    imported = bool(outcome.classification and outcome.classification.is_imported)
    lines: list[DraftLine] = []
    for field in BLOCK_ORDER:
        if field is DF.IMPORTER_NAME and not imported:
            continue
        if field is DF.PACKER_NAME and not ext.value_of(DF.PACKER_NAME):
            continue
        if field is DF.PACKING_DATE and not ext.value_of(DF.PACKING_DATE):
            continue
        value = ext.value_of(field).strip()
        result = check_by_field.get(field.value)
        if field is DF.RETAIL_SALE_PRICE and value:
            lines.append(DraftLine(field, f"MRP {value} (Inclusive of all taxes)",
                                   "detected" if result is CR.PASS else "computed"))
            continue
        if value and result in (CR.PASS, None, CR.NOT_APPLICABLE):
            lines.append(DraftLine(field, f"{_PREFIX.get(field, '')}{value}", "detected"))
            continue
        if field is DF.UNIT_SALE_PRICE:
            usp = compute_unit_sale_price(
                ext.value_of(DF.RETAIL_SALE_PRICE), ext.value_of(DF.NET_QUANTITY)
            )
            if usp:
                lines.append(DraftLine(field, f"Unit sale price: {usp}", "computed"))
                continue
        lines.append(DraftLine(field, TEMPLATES.get(field, field.label), "placeholder"))
    return lines


def render_draft_png(lines: list[DraftLine], title: str = "") -> bytes:
    """Render a draft declaration block as a label-style PNG."""
    from PIL import Image, ImageDraw, ImageFont

    def font(size: int, bold: bool = False):
        names = (
            ["arialbd.ttf", "DejaVuSans-Bold.ttf", "segoeuib.ttf"] if bold
            else ["arial.ttf", "DejaVuSans.ttf", "segoeui.ttf"]
        )
        for name in names:
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default()

    body, head, small = font(22), font(26, True), font(16)
    width = 980
    pad = 34
    line_h = 38
    height = pad * 2 + 70 + line_h * len(lines) + 40
    img = Image.new("RGB", (width, height), "#FFFDF7")
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((8, 8, width - 8, height - 8), radius=18, outline="#0E4749", width=3)
    draw.text((pad, pad - 4), title or "DRAFT · Compliant declaration block", fill="#0E4749", font=head)
    draw.text((pad, pad + 32), "Advisory draft generated by MetriGuard AI · verify against the "
              "Gazette text before printing", fill="#8A6A00", font=small)
    y = pad + 70
    colours = {"detected": "#0F172A", "computed": "#145C38", "placeholder": "#B3261E"}
    for line in lines:
        marker = {"detected": "✓", "computed": "＋", "placeholder": "✎"}[line.source]
        draw.text((pad, y), marker, fill=colours[line.source], font=body)
        draw.text((pad + 34, y), line.text, fill=colours[line.source], font=body)
        y += line_h
    draw.text((pad, y + 6), "✓ detected on the package   ＋ computed   ✎ value to be supplied",
              fill="#5B6472", font=small)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
