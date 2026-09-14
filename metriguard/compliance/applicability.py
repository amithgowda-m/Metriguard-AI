"""Applicability layer.

Not every declaration applies to every product. Country of origin is required
for imported packages, "best before" for commodities that may become unfit for
consumption, and so on. Evaluating a rule that does not apply would generate a
false violation, so applicability is resolved *before* validation.

Where applicability itself cannot be determined confidently (for example an
unclassifiable product), the answer is ``HUMAN_REVIEW`` - never a guess.
"""

from __future__ import annotations

from collections.abc import Callable

from ..core.enums import Applicability, ProductCategory
from .context import EvaluationContext

#: A condition returns (applies, explanation). ``applies`` may be None to mean
#: "cannot be determined" which escalates to HUMAN_REVIEW.
ConditionFn = Callable[[EvaluationContext], tuple[bool | None, str]]


def _is_imported(ctx: EvaluationContext) -> tuple[bool | None, str]:
    cls = ctx.classification
    if cls.is_imported:
        evidence = "; ".join(cls.import_evidence) or "import indicators present"
        return True, f"Product appears to be imported ({evidence})."
    if cls.import_evidence:
        return False, cls.import_evidence[0]
    return False, "No import indicators found on the package."


def _has_net_quantity(ctx: EvaluationContext) -> tuple[bool | None, str]:
    from ..core.enums import DeclarationField as DF

    if ctx.has(DF.NET_QUANTITY):
        return True, "A net quantity declaration was detected."
    return False, "No net quantity was detected, so unit checks do not apply."


def _has_mrp(ctx: EvaluationContext) -> tuple[bool | None, str]:
    from ..core.enums import DeclarationField as DF

    if ctx.has(DF.RETAIL_SALE_PRICE):
        return True, "A retail sale price declaration was detected."
    return False, "No retail sale price was detected, so format checks do not apply."


def _has_mrp_or_quantity(ctx: EvaluationContext) -> tuple[bool | None, str]:
    mrp, _ = _has_mrp(ctx)
    qty, _ = _has_net_quantity(ctx)
    if mrp or qty:
        return True, "A price and/or quantity declaration was detected."
    return False, "Neither a price nor a quantity declaration was detected."


def _is_perishable(ctx: EvaluationContext) -> tuple[bool | None, str]:
    cls = ctx.classification
    if cls.category is ProductCategory.UNKNOWN or cls.requires_review:
        return None, (
            "Product category could not be determined confidently, so it cannot be "
            "established whether the commodity may become unfit for consumption."
        )
    if cls.is_perishable:
        return True, (
            f"Classified as {cls.category.label}, which may become unfit for "
            "human consumption over time."
        )
    return False, (
        f"Classified as {cls.category.label}, which is not treated as a commodity "
        "that becomes unfit for human consumption."
    )


def _unit_price_applicable(ctx: EvaluationContext) -> tuple[bool | None, str]:
    """Rule 6(11) does not apply where MRP equals the unit sale price."""
    from ..core.enums import DeclarationField as DF
    from ..interpretation import patterns as P

    if not ctx.has(DF.NET_QUANTITY) or not ctx.has(DF.RETAIL_SALE_PRICE):
        return None, (
            "Net quantity and/or retail sale price are unavailable, so unit sale "
            "price applicability cannot be determined."
        )

    qty_text = ctx.value(DF.NET_QUANTITY)
    m = P.RE_QUANTITY_BARE.search(qty_text)
    if not m:
        return None, "Net quantity could not be parsed for unit price applicability."

    amount = P.normalize_number(m["amount"])
    unit = P.canonical_unit(m["unit"])
    if amount is None or not unit:
        return None, "Net quantity could not be parsed for unit price applicability."

    # Where the pack is exactly one base unit, MRP equals the unit sale price
    # and the declaration is not required.
    if unit in {"kg", "l", "m", "n"} and abs(amount - 1.0) < 1e-6:
        return False, (
            f"Net quantity is exactly 1 {unit}, so the retail sale price equals the "
            "unit sale price and no separate declaration is required."
        )
    return True, "A unit sale price declaration is expected for this pack size."


def _has_ecommerce_listing(ctx: EvaluationContext) -> tuple[bool | None, str]:
    if ctx.has_listing:
        return True, "An e-commerce listing was supplied for comparison."
    return False, "No e-commerce listing was supplied, so listing rules do not apply."


CONDITIONS: dict[str, ConditionFn] = {
    "is_imported": _is_imported,
    "has_net_quantity": _has_net_quantity,
    "has_mrp": _has_mrp,
    "has_mrp_or_quantity": _has_mrp_or_quantity,
    "is_perishable": _is_perishable,
    "unit_price_applicable": _unit_price_applicable,
    "has_ecommerce_listing": _has_ecommerce_listing,
}


def resolve_applicability(
    spec: dict, ctx: EvaluationContext
) -> tuple[Applicability, str]:
    """Resolve a rule's ``applicability_spec`` against the inspection context."""
    mode = (spec or {}).get("mode", "MANDATORY").upper()

    if mode == "MANDATORY":
        return Applicability.MANDATORY, "Applies to all pre-packaged commodities."
    if mode == "NOT_APPLICABLE":
        return Applicability.NOT_APPLICABLE, "Excluded by the ruleset."
    if mode == "OPTIONAL":
        return Applicability.OPTIONAL, "Advisory only."

    if mode == "CONDITIONAL":
        name = spec.get("condition", "")
        condition = CONDITIONS.get(name)
        if condition is None:
            return Applicability.HUMAN_REVIEW, (
                f"Unknown applicability condition '{name}' - referred for review."
            )
        applies, explanation = condition(ctx)
        if applies is None:
            return Applicability.HUMAN_REVIEW, explanation
        if applies:
            return Applicability.CONDITIONAL, explanation
        return Applicability.NOT_APPLICABLE, explanation

    return Applicability.HUMAN_REVIEW, f"Unrecognised applicability mode '{mode}'."
