"""E-commerce listing extraction and package-vs-listing comparison.

Rule 6(10) requires an e-commerce entity to display the mandatory declarations
(except month/year of manufacture) on the listing. Rule 18(1) prohibits sale
above the declared retail sale price. This module extracts declarations from a
listing - either a screenshot that has been OCR'd, or typed-in listing fields -
and diffs them against the package.

The comparison deliberately distinguishes MATCH / MISMATCH / REVIEW. Textual
differences in free-text fields (manufacturer names carry suffixes like
"Pvt Ltd", "India", "Ltd.") are routed to REVIEW rather than asserted as
violations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from ..core.enums import DeclarationField as DF
from .extractor import ExtractionResult, FieldCandidate, PageOcr, extract_declarations
from . import patterns as P

#: Fields compared across sources, in display order.
COMPARED_FIELDS: tuple[DF, ...] = (
    DF.GENERIC_NAME, DF.BRAND_NAME, DF.NET_QUANTITY,
    DF.RETAIL_SALE_PRICE, DF.MANUFACTURER_NAME, DF.COUNTRY_OF_ORIGIN,
)

#: Declarations an e-commerce listing must display under Rule 6(10). Month and
#: year of manufacture is expressly excluded by the sub-rule itself.
ECOMMERCE_REQUIRED_FIELDS: tuple[DF, ...] = (
    DF.MANUFACTURER_NAME, DF.GENERIC_NAME, DF.NET_QUANTITY,
    DF.RETAIL_SALE_PRICE, DF.CONSUMER_CARE,
)

#: Corporate suffixes stripped before comparing organisation names.
_ORG_NOISE = re.compile(
    r"\b(?:pvt|private|ltd|limited|llp|inc|corp|corporation|co|company|"
    r"industries|foods|india|and|&)\b\.?",
    re.IGNORECASE,
)

MATCH = "MATCH"
MISMATCH = "MISMATCH"
REVIEW = "REVIEW"
MISSING = "MISSING"


@dataclass
class FieldComparison:
    field: DF
    package_value: str
    listing_value: str
    result: str
    similarity: float = 0.0
    detail: str = ""

    @property
    def icon(self) -> str:
        return {MATCH: "✓", MISMATCH: "✕", REVIEW: "⚠", MISSING: "–"}[self.result]


@dataclass
class ListingComparison:
    comparisons: list[FieldComparison] = field(default_factory=list)
    missing_on_listing: list[DF] = field(default_factory=list)
    price_exceeds_mrp: bool = False
    package_mrp: float | None = None
    listing_mrp: float | None = None
    listing_selling_price: float | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def mismatches(self) -> list[FieldComparison]:
        return [c for c in self.comparisons if c.result == MISMATCH]

    @property
    def reviews(self) -> list[FieldComparison]:
        return [c for c in self.comparisons if c.result == REVIEW]

    @property
    def consistency_score(self) -> float:
        """0-100. MATCH counts full, REVIEW half, MISMATCH/MISSING zero."""
        scored = [c for c in self.comparisons if c.result != MISSING or c.package_value]
        if not scored:
            return 100.0
        earned = sum(
            1.0 if c.result == MATCH else 0.5 if c.result == REVIEW else 0.0
            for c in scored
        )
        return round(100.0 * earned / len(scored), 1)


RE_SELLING_PRICE = re.compile(
    r"(?:deal\s*price|selling\s*price|our\s*price|price|you\s*pay|offer\s*price)"
    r"[^0-9₹]{0,16}(?:₹|rs\.?|inr)?\s*(?P<amount>\d[\d,]*(?:\.\d{1,2})?)",
    re.IGNORECASE,
)


def extract_listing(pages: list[PageOcr]) -> ExtractionResult:
    """Extract declarations from e-commerce listing screenshots."""
    listing_pages = [p for p in pages if p.category == "ECOMMERCE_LISTING"]
    if not listing_pages:
        return ExtractionResult()

    result = extract_declarations(listing_pages)

    # Listings usually show a discounted selling price alongside a struck-out
    # MRP. Capture it separately - it drives the Rule 18(1) check.
    for page in listing_pages:
        for box in page.boxes:
            if m := RE_SELLING_PRICE.search(P.normalize_text(box.text)):
                amount = P.normalize_number(m["amount"])
                if amount and amount > 0:
                    result.notes.append(f"Listing selling price detected: ₹{amount:,.2f}")
                    result.fields.setdefault(
                        DF.UNIT_SALE_PRICE,
                        FieldCandidate(value=f"₹{amount:,.2f}", normalized_value=f"{amount:.2f}"),
                    )
                    break
    return result


def _normalise_org(value: str) -> str:
    cleaned = _ORG_NOISE.sub(" ", value.lower())
    return re.sub(r"[^a-z0-9 ]", " ", cleaned).strip()


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _compare_one(f: DF, package: str, listing: str) -> FieldComparison:
    if not package and not listing:
        return FieldComparison(f, "", "", MISSING, 0.0, "Not declared in either source.")
    if not listing:
        return FieldComparison(f, package, "", MISSING, 0.0, "Not shown on the listing.")
    if not package:
        return FieldComparison(f, "", listing, MISSING, 0.0, "Not found on the package.")

    # Prices: compare numerically, not textually.
    if f is DF.RETAIL_SALE_PRICE:
        p_val, l_val = P.normalize_number(package), P.normalize_number(listing)
        if p_val is None or l_val is None:
            return FieldComparison(f, package, listing, REVIEW, 0.0,
                                   "One of the values could not be parsed as a price.")
        if abs(p_val - l_val) < 0.01:
            return FieldComparison(f, package, listing, MATCH, 1.0, "Values agree.")
        return FieldComparison(
            f, package, listing, MISMATCH, 0.0,
            f"Package declares ₹{p_val:,.2f}; listing shows ₹{l_val:,.2f} "
            f"(difference ₹{abs(p_val - l_val):,.2f}).",
        )

    # Quantities: compare magnitude and unit after canonicalisation.
    if f is DF.NET_QUANTITY:
        p_parsed, l_parsed = _parse_quantity(package), _parse_quantity(listing)
        if p_parsed and l_parsed:
            if p_parsed == l_parsed:
                return FieldComparison(f, package, listing, MATCH, 1.0, "Values agree.")
            return FieldComparison(
                f, package, listing, MISMATCH, 0.0,
                f"Package declares {package}; listing shows {listing}.",
            )
        return FieldComparison(f, package, listing, REVIEW, 0.0,
                               "Quantity could not be parsed from one source.")

    # Free text: similarity with organisation-suffix normalisation.
    a, b = _normalise_org(package), _normalise_org(listing)
    sim = _similarity(a, b)
    if sim >= 0.90:
        return FieldComparison(f, package, listing, MATCH, sim, "Values agree.")
    if sim >= 0.55:
        return FieldComparison(
            f, package, listing, REVIEW, sim,
            f"Values are similar but not identical ({sim:.0%} match) - verify manually.",
        )
    return FieldComparison(
        f, package, listing, MISMATCH, sim,
        f"Values differ substantially ({sim:.0%} match).",
    )


def _parse_quantity(value: str) -> tuple[float, str] | None:
    """Parse '500 g' into a comparable (magnitude_in_base_unit, dimension)."""
    m = P.RE_QUANTITY_BARE.search(value)
    if not m:
        return None
    amount = P.normalize_number(m["amount"])
    unit = P.canonical_unit(m["unit"])
    if amount is None or not unit:
        return None
    # Normalise to a base unit so 0.5 kg == 500 g.
    factors = {"mg": (0.001, "mass"), "g": (1.0, "mass"), "kg": (1000.0, "mass"),
               "ml": (1.0, "volume"), "l": (1000.0, "volume"),
               "mm": (0.1, "length"), "cm": (1.0, "length"), "m": (100.0, "length"),
               "n": (1.0, "count")}
    factor, dimension = factors.get(unit, (1.0, unit))
    return (round(amount * factor, 6), dimension)


def compare_sources(
    package: ExtractionResult, listing: ExtractionResult
) -> ListingComparison:
    """Diff package declarations against e-commerce listing declarations."""
    comparison = ListingComparison()

    for f in COMPARED_FIELDS:
        comparison.comparisons.append(
            _compare_one(f, package.value_of(f).strip(), listing.value_of(f).strip())
        )

    # Rule 6(10): which mandatory declarations are absent from the listing?
    comparison.missing_on_listing = [
        f for f in ECOMMERCE_REQUIRED_FIELDS if not listing.has(f)
    ]

    # Rule 18(1): is the listing selling above the declared MRP?
    comparison.package_mrp = P.normalize_number(package.value_of(DF.RETAIL_SALE_PRICE))
    comparison.listing_mrp = P.normalize_number(listing.value_of(DF.RETAIL_SALE_PRICE))
    selling = P.normalize_number(listing.value_of(DF.UNIT_SALE_PRICE))
    comparison.listing_selling_price = selling

    if comparison.package_mrp is not None:
        for label, value in (("listed MRP", comparison.listing_mrp),
                             ("listing selling price", selling)):
            if value is not None and value > comparison.package_mrp + 0.01:
                comparison.price_exceeds_mrp = True
                comparison.notes.append(
                    f"The {label} (₹{value:,.2f}) exceeds the MRP declared on the "
                    f"package (₹{comparison.package_mrp:,.2f}) - see Rule 18(1)."
                )

    return comparison
