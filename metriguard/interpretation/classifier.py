"""Product classification and import detection.

Classification exists only to decide *which conditional rules apply* - it is
never itself a compliance finding. When the signal is weak the result is
``UNKNOWN``, which the applicability engine routes to HUMAN REVIEW rather than
guessing and producing a spurious violation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core.enums import ProductCategory as PC

#: Weighted keyword evidence per category. Weights reflect how strongly a term
#: discriminates: "shampoo" is decisive, "pack" is not.
CATEGORY_KEYWORDS: dict[PC, dict[str, float]] = {
    PC.FOOD: {
        "ingredients": 3.0, "nutrition": 3.0, "nutritional": 3.0, "fssai": 4.0,
        "best before": 2.0, "veg": 1.5, "non-veg": 1.5, "vegetarian": 1.5,
        "energy": 1.0, "protein": 2.0, "carbohydrate": 2.0, "fat": 1.0,
        "biscuit": 3.0, "snack": 2.5, "oats": 3.0, "atta": 3.0, "flour": 2.5,
        "rice": 2.5, "tea": 2.5, "coffee": 2.5, "spice": 2.5, "masala": 2.5,
        "sugar": 2.0, "salt": 2.0, "oil": 1.5, "juice": 2.5, "beverage": 2.5,
        "chocolate": 3.0, "noodles": 3.0, "pickle": 2.5, "ghee": 3.0,
        "allergen": 2.5, "store in a cool": 1.0, "edible": 2.0,
    },
    PC.COSMETIC: {
        "cosmetic": 4.0, "lipstick": 3.5, "foundation": 2.0, "kajal": 3.5,
        "mascara": 3.5, "nail polish": 3.5, "fragrance": 2.0, "perfume": 3.0,
        "eau de": 3.0, "cream": 1.5, "lotion": 2.0, "spf": 2.5, "sunscreen": 3.0,
        "shade": 1.5, "cdsco": 3.0, "drugs and cosmetics": 4.0,
    },
    PC.PERSONAL_CARE: {
        "shampoo": 3.5, "conditioner": 3.0, "soap": 3.0, "body wash": 3.5,
        "toothpaste": 3.5, "deodorant": 3.0, "handwash": 3.0, "sanitizer": 3.0,
        "face wash": 3.5, "moisturiser": 2.5, "moisturizer": 2.5,
        "external use only": 2.5, "hair oil": 3.0, "talc": 3.0,
    },
    PC.HOUSEHOLD: {
        "detergent": 3.5, "dishwash": 3.5, "cleaner": 2.5, "disinfectant": 3.0,
        "floor cleaner": 3.5, "toilet": 2.0, "bleach": 3.0, "phenyl": 3.0,
        "keep away from children": 1.5, "freshener": 2.5, "insecticide": 3.0,
    },
    PC.ELECTRONICS: {
        "warranty": 2.0, "voltage": 3.0, "volt": 2.0, "watt": 2.5, "battery": 2.5,
        "adapter": 2.5, "charger": 3.0, "bis": 1.5, "isi": 1.5, "model no": 2.5,
        "serial": 1.5, "hz": 2.0, "mah": 3.0, "bluetooth": 3.0, "usb": 2.5,
        "e-waste": 3.0, "imei": 3.0,
    },
    PC.STATIONERY: {
        "notebook": 3.5, "pencil": 3.0, "eraser": 3.0, "sharpener": 3.0,
        "gel pen": 3.5, "ball pen": 3.5, "stapler": 3.0, "ruled": 2.0,
        "pages": 1.5, "gsm": 2.0, "a4": 1.5,
    },
    PC.APPAREL: {
        "cotton": 2.0, "polyester": 2.5, "size": 1.0, "wash": 1.0, "fabric": 2.5,
        "garment": 3.0, "shirt": 2.5, "trouser": 2.5, "saree": 3.0, "kurta": 3.0,
        "machine wash": 2.5, "do not bleach": 2.5,
    },
}

#: Terms that indicate the package is imported (triggers Rules 6(1)(a)/(aa)).
IMPORT_INDICATORS = (
    "imported by", "importer", "country of origin", "made in", "product of",
    "imported and marketed by", "date of import",
)

#: Countries that, when named as origin, imply an import into India.
_NON_INDIA = re.compile(
    r"\b(?:usa|u\.s\.a|united states|china|germany|france|italy|japan|korea|"
    r"thailand|vietnam|malaysia|indonesia|singapore|uae|switzerland|swiss|spain|"
    r"netherlands|belgium|poland|turkey|brazil|australia|canada|uk|"
    r"united kingdom|england|taiwan|mexico|sri lanka|bangladesh|nepal)\b",
    re.IGNORECASE,
)

#: Commodities that may become unfit for consumption - triggers Rule 6(1)(da).
PERISHABLE_CATEGORIES = {PC.FOOD, PC.COSMETIC}


@dataclass
class Classification:
    category: PC
    confidence: float
    is_imported: bool
    import_evidence: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)
    matched_terms: list[str] = field(default_factory=list)

    @property
    def requires_review(self) -> bool:
        return self.category is PC.UNKNOWN or self.confidence < 0.35

    @property
    def is_perishable(self) -> bool:
        return self.category in PERISHABLE_CATEGORIES


def classify(text: str) -> Classification:
    """Classify a product from the concatenated OCR text of its package."""
    lowered = (text or "").lower()
    if not lowered.strip():
        return Classification(PC.UNKNOWN, 0.0, False)

    scores: dict[PC, float] = {}
    matched: dict[PC, list[str]] = {}

    for category, keywords in CATEGORY_KEYWORDS.items():
        total = 0.0
        hits: list[str] = []
        for term, weight in keywords.items():
            if term in lowered:
                total += weight
                hits.append(term)
        if total > 0:
            scores[category] = total
            matched[category] = hits

    if not scores:
        return Classification(PC.UNKNOWN, 0.0, _detect_import(lowered)[0],
                              _detect_import(lowered)[1])

    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    top_cat, top_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0

    # Confidence combines absolute evidence with margin over the runner-up, so
    # an ambiguous label (food vs personal care) stays low-confidence.
    absolute = min(1.0, top_score / 8.0)
    margin = (top_score - runner_up) / top_score if top_score else 0.0
    confidence = round(min(0.97, 0.55 * absolute + 0.45 * (absolute * margin) + 0.15 * absolute), 3)

    category = top_cat if confidence >= 0.35 else PC.UNKNOWN
    imported, evidence = _detect_import(lowered)

    return Classification(
        category=category,
        confidence=confidence,
        is_imported=imported,
        import_evidence=evidence,
        scores={c.value: round(s, 2) for c, s in ranked},
        matched_terms=matched.get(top_cat, [])[:12],
    )


def _detect_import(lowered: str) -> tuple[bool, list[str]]:
    """Detect import signals. Explicit 'Country of Origin: India' is not one."""
    evidence: list[str] = []

    for term in IMPORT_INDICATORS:
        if term in lowered:
            evidence.append(f"Label text contains '{term}'")

    if match := _NON_INDIA.search(lowered):
        evidence.append(f"Non-Indian country named: '{match.group(0)}'")
        return True, evidence

    # "Imported by" is decisive on its own; "country of origin: india" is not.
    decisive = any(
        t in lowered for t in ("imported by", "importer", "date of import")
    )
    if decisive:
        return True, evidence

    if re.search(r"(?:country\s*of\s*origin|made\s*in|product\s*of)\s*[:\-]?\s*india\b", lowered):
        return False, ["Country of origin declared as India - treated as domestic."]

    return False, evidence
