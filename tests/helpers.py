"""Test helpers for building evaluation contexts without running the pipeline."""

from __future__ import annotations

from metriguard.compliance.context import EvaluationContext
from metriguard.interpretation.classifier import classify
from metriguard.interpretation.extractor import extract_declarations
from metriguard.perception.quality import QualityMetrics
from metriguard.vision.readability import assess_readability


def good_quality(score: float = 85.0) -> QualityMetrics:
    """Quality metrics representing a clean, well-lit photograph."""
    return QualityMetrics(
        blur_score=score, contrast_score=score, brightness_score=score,
        skew_penalty=100.0, quality_score=score,
        raw_laplacian_var=400.0, raw_rms_contrast=65.0,
        raw_mean_brightness=128.0, skew_deg=0.0,
    )


def _measure_key_fields(extraction, pages, requirement, mm_per_px=None):
    """Mirror the pipeline's font measurement of the key declarations."""
    from metriguard.core.enums import DeclarationField as DF
    from metriguard.vision.font_analysis import assess_font

    measurements = []
    for field in (DF.RETAIL_SALE_PRICE, DF.NET_QUANTITY):
        candidate = extraction.get(field)
        if candidate is None or candidate.ref is None:
            continue
        page = next((p for p in pages if p.image_key == candidate.ref.image_key), None)
        if page is None:
            continue
        box = next(
            (b for b in page.boxes if b.line_index == candidate.ref.ocr_index), None
        )
        if box is None:
            continue
        measurements.append(
            assess_font(
                text=box.text,
                char_height_px=box.char_height_px,
                avg_char_width_px=box.avg_char_width_px,
                mm_per_px=mm_per_px,
                requirement=requirement if mm_per_px else None,
            )
        )
    return measurements


def build_context(
    pages,
    *,
    quality: QualityMetrics | None = None,
    listing=None,
    comparison=None,
    font_measurements=None,
    rule7_requirement=None,
    contrast_by_field=None,
    is_calibrated: bool = False,
) -> EvaluationContext:
    """Assemble an EvaluationContext the way the pipeline would."""
    extraction = extract_declarations(pages)
    package_text = "\n".join(
        p.text for p in pages if p.category != "ECOMMERCE_LISTING"
    )
    classification = classify(package_text)
    quality = quality or good_quality()
    boxes = [b for p in pages for b in p.boxes]

    if font_measurements is None:
        font_measurements = _measure_key_fields(extraction, pages, rule7_requirement)

    return EvaluationContext(
        extraction=extraction,
        classification=classification,
        readability=assess_readability(boxes, quality),
        pages=pages,
        quality_by_image={p.image_key: quality for p in pages},
        font_measurements=font_measurements or [],
        rule7_requirement=rule7_requirement,
        contrast_by_field=contrast_by_field or {},
        listing=listing,
        comparison=comparison,
        is_calibrated=is_calibrated,
    )
