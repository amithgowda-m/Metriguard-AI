"""Structured declaration extraction from OCR output.

Every extracted value keeps a pointer back to the exact OCR box (and therefore
the exact pixels) it came from. That provenance is what makes the evidence
chain in the UI real rather than decorative.

Matching runs in two passes per field:

1. **Inline** - the label and its value share one OCR box
   (``"MRP Rs. 249.00"``).
2. **Adjacent** - the label sits in one box and the value in the next box(es)
   in reading order (``"Net Quantity:"`` / ``"500 g"``), which is common on
   multi-column packaging.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field as dc_field

from ..core.enums import DeclarationField as DF
from ..core.enums import ExtractionSource
from ..perception.ocr_engine import OcrBox
from . import patterns as P

#: How many following boxes to glue on when hunting for an adjacent value.
ADJACENT_LOOKAHEAD = 2


@dataclass
class SourceRef:
    """Pointer from a value back to the pixels that produced it."""

    image_key: str
    ocr_index: int
    bbox: tuple[int, int, int, int]
    raw_text: str
    ocr_confidence: float = 0.0


@dataclass
class FieldCandidate:
    value: str
    normalized_value: str = ""
    confidence: float = 0.0
    source: ExtractionSource = ExtractionSource.REGEX
    ref: SourceRef | None = None
    note: str = ""


@dataclass
class PageOcr:
    """OCR output for a single uploaded image."""

    image_key: str
    category: str
    boxes: list[OcrBox]
    image_id: int | None = None

    @property
    def text(self) -> str:
        return "\n".join(b.text for b in self.boxes)


@dataclass
class ExtractionResult:
    fields: dict[DF, FieldCandidate] = dc_field(default_factory=dict)
    #: Every price-like value seen, for the ambiguous-MRP check (LM-PC-012).
    price_candidates: list[FieldCandidate] = dc_field(default_factory=list)
    #: Quantities using non-standard units (LM-PC-006).
    nonstandard_quantities: list[FieldCandidate] = dc_field(default_factory=list)
    scripts: set[str] = dc_field(default_factory=set)
    mrp_inclusive_of_taxes: bool = False
    notes: list[str] = dc_field(default_factory=list)

    def get(self, f: DF) -> FieldCandidate | None:
        return self.fields.get(f)

    def value_of(self, f: DF) -> str:
        cand = self.fields.get(f)
        return cand.value if cand else ""

    def has(self, f: DF) -> bool:
        cand = self.fields.get(f)
        return bool(cand and cand.value.strip())


# --------------------------------------------------------------------------- #
# Context building
# --------------------------------------------------------------------------- #
@dataclass
class _Context:
    """A text window plus the box that should be credited as its source."""

    text: str
    primary: OcrBox
    page: PageOcr
    is_adjacent: bool = False

    def ref(self) -> SourceRef:
        return SourceRef(
            image_key=self.page.image_key,
            ocr_index=self.primary.line_index,
            bbox=self.primary.bbox,
            raw_text=self.primary.text,
            ocr_confidence=self.primary.confidence,
        )


def _contexts(pages: list[PageOcr]) -> list[_Context]:
    """Yield inline contexts first, then label+following-box contexts."""
    out: list[_Context] = []
    for page in pages:
        for i, box in enumerate(page.boxes):
            out.append(_Context(P.normalize_text(box.text), box, page))
    for page in pages:
        for i, box in enumerate(page.boxes):
            for span in range(1, ADJACENT_LOOKAHEAD + 1):
                if i + span >= len(page.boxes):
                    break
                joined = " ".join(
                    b.text for b in page.boxes[i : i + span + 1]
                )
                # Credit the box holding the value, not the label.
                out.append(
                    _Context(
                        P.normalize_text(joined),
                        page.boxes[i + span],
                        page,
                        is_adjacent=True,
                    )
                )
    return out


def _confidence(ctx: _Context, base: float) -> float:
    """Blend pattern strength with OCR confidence, penalising adjacency."""
    ocr_conf = max(0.0, min(1.0, ctx.primary.confidence))
    score = base * (0.55 + 0.45 * ocr_conf)
    if ctx.is_adjacent:
        score *= 0.88
    return round(min(0.99, score), 4)


def _best(cands: list[FieldCandidate]) -> FieldCandidate | None:
    return max(cands, key=lambda c: c.confidence) if cands else None


# --------------------------------------------------------------------------- #
# Field extractors
# --------------------------------------------------------------------------- #
def _extract_mrp(ctxs: list[_Context], result: ExtractionResult) -> None:
    labelled: list[FieldCandidate] = []
    bare: list[FieldCandidate] = []

    for ctx in ctxs:
        if P.RE_INCLUSIVE_TAXES.search(ctx.text):
            result.mrp_inclusive_of_taxes = True

        # A unit sale price (Rule 6(11)) is a lawfully separate declaration, not
        # a competing MRP. Counting it would wrongly flag LM-PC-012.
        if P.RE_UNIT_SALE_PRICE.search(ctx.text):
            continue

        for m in P.RE_MRP_LABELLED.finditer(ctx.text):
            amount = P.normalize_number(m["amount"])
            if amount is None or amount <= 0:
                continue
            labelled.append(
                FieldCandidate(
                    value=f"₹{amount:,.2f}",
                    normalized_value=f"{amount:.2f}",
                    confidence=_confidence(ctx, 0.95),
                    ref=ctx.ref(),
                    note="Matched an explicit MRP / retail sale price label.",
                )
            )

        if not P.RE_MRP_LABELLED.search(ctx.text):
            for m in P.RE_PRICE_CURRENCY.finditer(ctx.text):
                amount = P.normalize_number(m["amount"])
                if amount is None or amount <= 0:
                    continue
                bare.append(
                    FieldCandidate(
                        value=f"₹{amount:,.2f}",
                        normalized_value=f"{amount:.2f}",
                        confidence=_confidence(ctx, 0.62),
                        ref=ctx.ref(),
                        note="Currency amount without an explicit MRP label.",
                    )
                )

    # Deduplicate by amount, keeping the highest-confidence sighting of each.
    seen: dict[str, FieldCandidate] = {}
    for cand in sorted(labelled + bare, key=lambda c: -c.confidence):
        seen.setdefault(cand.normalized_value, cand)
    result.price_candidates = sorted(seen.values(), key=lambda c: -c.confidence)

    best = _best(labelled) or _best(bare)
    if best:
        result.fields[DF.RETAIL_SALE_PRICE] = best


_RE_NUTRITION_CONTEXT = re.compile(
    r"protein|carbohydrate|\bfat\b|fats|sugar|sodium|fibre|fiber|energy|kcal|"
    r"cholesterol|calcium|iron|vitamin|serving|per\s*100|nutrition|nutritional|"
    r"\brda\b|%\s*dv",
    re.IGNORECASE,
)


def _extract_net_quantity(ctxs: list[_Context], result: ExtractionResult) -> None:
    labelled: list[FieldCandidate] = []
    bare: list[FieldCandidate] = []

    for ctx in ctxs:
        for m in P.RE_NET_QUANTITY_LABELLED.finditer(ctx.text):
            amount = P.normalize_number(m["amount"])
            unit = P.canonical_unit(m["unit"])
            if amount is None or not unit:
                continue
            labelled.append(
                FieldCandidate(
                    value=f"{_fmt_qty(amount)} {unit}",
                    normalized_value=f"{amount}|{unit}",
                    confidence=_confidence(ctx, 0.95),
                    ref=ctx.ref(),
                    note="Matched an explicit net quantity label.",
                )
            )

        for m in P.RE_QUANTITY_NONSTANDARD.finditer(ctx.text):
            amount = P.normalize_number(m["amount"])
            if amount is None:
                continue
            result.nonstandard_quantities.append(
                FieldCandidate(
                    value=f"{_fmt_qty(amount)} {m['unit']}",
                    normalized_value=f"{amount}|{m['unit'].lower()}",
                    confidence=_confidence(ctx, 0.80),
                    ref=ctx.ref(),
                    note=f"'{m['unit']}' is not a standard unit under Rule 6(1)(c).",
                )
            )

        if not P.RE_NET_QUANTITY_LABELLED.search(ctx.text) and not ctx.is_adjacent:
            # A bare "500 g" is a plausible net quantity, but much weaker
            # evidence - and must not swallow a price like "Rs 249".
            if P.RE_PRICE_CURRENCY.search(ctx.text) or P.RE_MRP_LABELLED.search(ctx.text):
                continue
            # Nutrient amounts ("Protein 6 g", "per 100 g") are quantities but
            # never the net quantity of the package.
            if _RE_NUTRITION_CONTEXT.search(ctx.text):
                continue
            for m in P.RE_QUANTITY_BARE.finditer(ctx.text):
                amount = P.normalize_number(m["amount"])
                unit = P.canonical_unit(m["unit"])
                if amount is None or not unit or unit == "n":
                    continue
                bare.append(
                    FieldCandidate(
                        value=f"{_fmt_qty(amount)} {unit}",
                        normalized_value=f"{amount}|{unit}",
                        confidence=_confidence(ctx, 0.55),
                        ref=ctx.ref(),
                        note="Quantity detected without an explicit 'Net Quantity' label.",
                    )
                )

    best = _best(labelled) or _best(bare)
    if best:
        result.fields[DF.NET_QUANTITY] = best


def _fmt_qty(amount: float) -> str:
    return f"{amount:g}"


def _extract_unit_sale_price(ctxs: list[_Context], result: ExtractionResult) -> None:
    cands = []
    for ctx in ctxs:
        for m in P.RE_UNIT_SALE_PRICE.finditer(ctx.text):
            amount = P.normalize_number(m["amount"])
            unit = P.canonical_unit(m["unit"])
            if amount is None or not unit:
                continue
            cands.append(
                FieldCandidate(
                    value=f"₹{amount:,.2f} per {unit}",
                    normalized_value=f"{amount:.2f}|{unit}",
                    confidence=_confidence(ctx, 0.90),
                    ref=ctx.ref(),
                )
            )
    if best := _best(cands):
        result.fields[DF.UNIT_SALE_PRICE] = best


def _clean_entity(raw: str) -> str:
    """Trim a captured organisation/person name to something presentable."""
    text = P.normalize_text(raw)
    # Cut at the next label keyword if the regex over-captured.
    text = re.split(
        r"\b(?:net\s*(?:qty|quantity|wt)|m\.?r\.?p|maximum\s+retail|best\s*before|"
        r"consumer\s*care|customer\s*care|country\s*of\s*origin|batch|mfg|use\s*by)\b",
        text, maxsplit=1, flags=re.IGNORECASE,
    )[0]
    return text.strip(" :;,-–—.").strip()


def _is_plausible_entity(name: str) -> bool:
    """Reject captures that are really dates, prices or bare numbers.

    Without this, "Mfg Date: 03/2026" satisfies a manufacturer pattern and the
    wrong anchor then drags the address heuristic onto the wrong line too.
    """
    if len(name) < 3:
        return False
    if P.RE_LOOKS_LIKE_DATE.match(name):
        return False
    if P.RE_PRICE_CURRENCY.search(name):
        return False
    # An organisation name must contain some letters, not just digits/symbols.
    letters = sum(ch.isalpha() for ch in name)
    return letters >= 3 and letters / len(name) >= 0.4


def _extract_entities(ctxs: list[_Context], result: ExtractionResult) -> None:
    specs = [
        (P.RE_IMPORTER, DF.IMPORTER_NAME, 0.92),
        (P.RE_PACKER, DF.PACKER_NAME, 0.85),
        (P.RE_MANUFACTURER, DF.MANUFACTURER_NAME, 0.90),
    ]
    for regex, field, base in specs:
        cands = []
        for ctx in ctxs:
            m = regex.search(ctx.text)
            if not m:
                continue
            name = _clean_entity(m["name"])
            if not _is_plausible_entity(name):
                continue
            cands.append(
                FieldCandidate(
                    value=name,
                    normalized_value=name.lower(),
                    confidence=_confidence(ctx, base),
                    ref=ctx.ref(),
                )
            )
        if best := _best(cands):
            result.fields[field] = best

    # Address: the line following the entity name is the conventional layout.
    _extract_addresses(ctxs, result)


_ADDRESS_HINT = re.compile(
    r"\b(?:plot|road|rd\.?|street|st\.?|lane|nagar|colony|sector|phase|block|"
    r"industrial|estate|midc|district|dist\.?|taluk|village|po\b|p\.o\.|"
    r"pin\b|pin\s*code|india|floor|building|tower|no\.?\s*\d)\b|\b\d{6}\b",
    re.IGNORECASE,
)

_ENTITY_ADDRESS_PAIRS = [
    (DF.MANUFACTURER_NAME, DF.MANUFACTURER_ADDRESS),
    (DF.PACKER_NAME, DF.PACKER_ADDRESS),
    (DF.IMPORTER_NAME, DF.IMPORTER_ADDRESS),
]


def _extract_addresses(ctxs: list[_Context], result: ExtractionResult) -> None:
    """Attach an address to each detected entity from nearby address-like text."""
    address_ctxs = [
        ctx for ctx in ctxs
        if not ctx.is_adjacent and _ADDRESS_HINT.search(ctx.text) and len(ctx.text) > 10
    ]
    if not address_ctxs:
        return

    for name_field, addr_field in _ENTITY_ADDRESS_PAIRS:
        anchor = result.fields.get(name_field)
        if not anchor or not anchor.ref:
            continue
        same_page = [
            ctx for ctx in address_ctxs
            if ctx.page.image_key == anchor.ref.image_key
        ]
        if not same_page:
            continue
        # Prefer the address line immediately below the entity name.
        below = [
            ctx for ctx in same_page
            if ctx.primary.line_index > anchor.ref.ocr_index
        ]
        chosen = min(
            below or same_page,
            key=lambda c: abs(c.primary.line_index - anchor.ref.ocr_index),
        )
        result.fields[addr_field] = FieldCandidate(
            value=P.normalize_text(chosen.text),
            normalized_value=P.normalize_text(chosen.text).lower(),
            confidence=_confidence(chosen, 0.72),
            source=ExtractionSource.HEURISTIC,
            ref=chosen.ref(),
            note="Address inferred from the line adjacent to the entity name.",
        )


def _extract_country(ctxs: list[_Context], result: ExtractionResult) -> None:
    cands = []
    for ctx in ctxs:
        m = P.RE_COUNTRY_OF_ORIGIN.search(ctx.text)
        if not m:
            continue
        country = _clean_entity(m["country"])
        if len(country) < 3:
            continue
        cands.append(
            FieldCandidate(
                value=country.title(),
                normalized_value=country.lower(),
                confidence=_confidence(ctx, 0.90),
                ref=ctx.ref(),
            )
        )
    if best := _best(cands):
        result.fields[DF.COUNTRY_OF_ORIGIN] = best


def _extract_generic_name(ctxs: list[_Context], result: ExtractionResult) -> None:
    cands = []
    for ctx in ctxs:
        m = P.RE_GENERIC_NAME.search(ctx.text)
        if not m:
            continue
        name = _clean_entity(m["name"])
        if len(name) < 2:
            continue
        cands.append(
            FieldCandidate(
                value=name,
                normalized_value=name.lower(),
                confidence=_confidence(ctx, 0.93),
                ref=ctx.ref(),
            )
        )
    if best := _best(cands):
        result.fields[DF.GENERIC_NAME] = best

    _extract_brand_name(ctxs, result)


def _extract_brand_name(ctxs: list[_Context], result: ExtractionResult) -> None:
    """Heuristic: the largest text on the front face is usually the brand."""
    front = [
        ctx for ctx in ctxs
        if not ctx.is_adjacent and ctx.page.category in ("FRONT", "OTHER")
    ]
    if not front:
        front = [ctx for ctx in ctxs if not ctx.is_adjacent]
    if not front:
        return

    def is_plausible_brand(ctx: _Context) -> bool:
        t = ctx.text
        if len(t) < 3 or len(t) > 40:
            return False
        if any(ch.isdigit() for ch in t):
            return False
        return not re.search(
            r"\b(?:mrp|net|qty|quantity|mfg|mfd|best\s*before|consumer|customer|"
            r"care|origin|manufactured|packed|price|ingredients)\b",
            t, re.IGNORECASE,
        )

    plausible = [c for c in front if is_plausible_brand(c)]
    if not plausible:
        return
    chosen = max(plausible, key=lambda c: c.primary.char_height_px)
    result.fields[DF.BRAND_NAME] = FieldCandidate(
        value=P.normalize_text(chosen.text),
        normalized_value=P.normalize_text(chosen.text).lower(),
        confidence=_confidence(chosen, 0.62),
        source=ExtractionSource.HEURISTIC,
        ref=chosen.ref(),
        note="Largest non-declaration text on the front panel.",
    )


def _extract_consumer_care(ctxs: list[_Context], result: ExtractionResult) -> None:
    """Consumer care needs a contact channel, not just the words 'Consumer Care'."""
    cands = []
    for ctx in ctxs:
        email = P.RE_EMAIL.search(ctx.text)
        phone = P.RE_PHONE.search(ctx.text)
        labelled = bool(P.RE_CONSUMER_CARE_LABEL.search(ctx.text))
        if not (email or phone):
            continue

        parts = []
        if email:
            parts.append(email.group(0))
        if phone:
            parts.append(phone.group(0).strip())

        # Strongest when a care label and both channels are present.
        base = 0.70 + (0.12 if labelled else 0.0) + (0.10 if (email and phone) else 0.0)
        cands.append(
            FieldCandidate(
                value=" | ".join(parts),
                normalized_value=" ".join(parts).lower(),
                confidence=_confidence(ctx, min(0.95, base)),
                ref=ctx.ref(),
                note=(
                    f"{'Labelled' if labelled else 'Unlabelled'} contact details "
                    f"({'email' if email else ''}{' + ' if email and phone else ''}"
                    f"{'phone' if phone else ''})."
                ),
            )
        )
    if best := _best(cands):
        result.fields[DF.CONSUMER_CARE] = best


def _extract_dates(ctxs: list[_Context], result: ExtractionResult) -> None:
    specs = [
        (P.RE_MFG_DATE, DF.MANUFACTURE_DATE, 0.90),
        (P.RE_BEST_BEFORE, DF.BEST_BEFORE, 0.90),
        (P.RE_IMPORT_DATE, DF.IMPORT_DATE, 0.88),
    ]
    for regex, field, base in specs:
        cands = []
        for ctx in ctxs:
            m = regex.search(ctx.text)
            if not m:
                continue
            raw = P.normalize_text(m["value"])
            parsed, fmt = P.parse_date_value(raw)
            # A "Best Before 6 months from packing" style declaration parses to
            # nothing but is still a real declaration, so keep it with a note.
            cands.append(
                FieldCandidate(
                    value=raw,
                    normalized_value=parsed.isoformat() if parsed else "",
                    confidence=_confidence(ctx, base if parsed else base * 0.75),
                    ref=ctx.ref(),
                    note=f"Date format: {fmt}",
                )
            )
        if best := _best(cands):
            result.fields[field] = best

    # "Packed on" feeds the packing-date field as well as manufacture date.
    if DF.MANUFACTURE_DATE in result.fields:
        for ctx in ctxs:
            if re.search(r"pack(?:ed|ing)\s*(?:on|date)", ctx.text, re.IGNORECASE):
                m = P.RE_MFG_DATE.search(ctx.text)
                if m:
                    raw = P.normalize_text(m["value"])
                    parsed, fmt = P.parse_date_value(raw)
                    result.fields[DF.PACKING_DATE] = FieldCandidate(
                        value=raw,
                        normalized_value=parsed.isoformat() if parsed else "",
                        confidence=_confidence(ctx, 0.88),
                        ref=ctx.ref(),
                        note=f"Date format: {fmt}",
                    )
                break


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def extract_declarations(pages: list[PageOcr]) -> ExtractionResult:
    """Run the full deterministic extraction over every OCR'd page."""
    result = ExtractionResult()
    package_pages = [p for p in pages if p.category != "ECOMMERCE_LISTING"]
    target = package_pages or pages
    if not target:
        result.notes.append("No OCR text was available for extraction.")
        return result

    ctxs = _contexts(target)

    _extract_mrp(ctxs, result)
    _extract_net_quantity(ctxs, result)
    _extract_unit_sale_price(ctxs, result)
    _extract_entities(ctxs, result)
    _extract_country(ctxs, result)
    _extract_generic_name(ctxs, result)
    _extract_consumer_care(ctxs, result)
    _extract_dates(ctxs, result)

    for page in target:
        result.scripts |= P.detect_script(page.text)

    if len(result.price_candidates) > 1:
        values = ", ".join(c.value for c in result.price_candidates[:4])
        result.notes.append(f"Multiple price-like values detected: {values}")

    return result
