"""Machine-generated readability indicator.

This is an engineering signal that helps an inspector triage images. It is NOT
a statutory measurement, and every surface that displays it must say so - see
:data:`READABILITY_DISCLAIMER`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..perception.ocr_engine import OcrBox
from ..perception.quality import QualityMetrics

READABILITY_DISCLAIMER = (
    "This is a machine-generated indicator derived from image quality and OCR "
    "confidence. It is not itself a statutory legal measurement of legibility "
    "under Rule 9(1)(a)."
)

#: Component weights. OCR confidence dominates because it is the most direct
#: available proxy for whether text can actually be read.
WEIGHTS = {
    "ocr_confidence": 0.35,
    "image_quality": 0.30,
    "text_size": 0.20,
    "detection_density": 0.15,
}

#: Character height (px, at analysis resolution) treated as comfortably legible.
COMFORTABLE_CHAR_HEIGHT_PX = 26.0


@dataclass
class ReadabilityReport:
    score: float
    components: dict[str, float] = field(default_factory=dict)
    findings: list[str] = field(default_factory=list)
    low_confidence_boxes: list[OcrBox] = field(default_factory=list)
    small_text_boxes: list[OcrBox] = field(default_factory=list)

    @property
    def band(self) -> str:
        if self.score >= 80:
            return "Good"
        if self.score >= 60:
            return "Acceptable"
        if self.score >= 40:
            return "Marginal"
        return "Poor"

    @property
    def needs_field_verification(self) -> bool:
        return self.score < 60


def _clamp(v: float) -> float:
    return float(max(0.0, min(100.0, v)))


def assess_readability(
    boxes: list[OcrBox],
    quality: QualityMetrics,
    *,
    low_confidence_threshold: float = 0.70,
) -> ReadabilityReport:
    """Combine OCR confidence, image quality and text geometry into 0-100."""
    if not boxes:
        return ReadabilityReport(
            score=0.0,
            components={k: 0.0 for k in WEIGHTS},
            findings=[
                "No text was detected in this image. The declarations cannot be "
                "assessed automatically - re-capture the label or verify in the field."
            ],
        )

    confidences = [b.confidence for b in boxes]
    mean_conf = sum(confidences) / len(confidences)
    conf_component = _clamp(mean_conf * 100.0)

    quality_component = _clamp(quality.quality_score)

    heights = [b.char_height_px for b in boxes if b.char_height_px > 0]
    median_height = sorted(heights)[len(heights) // 2] if heights else 0.0
    size_component = _clamp(100.0 * min(1.0, median_height / COMFORTABLE_CHAR_HEIGHT_PX))

    # Very few detections on a label usually means text was missed entirely.
    density_component = _clamp(100.0 * min(1.0, len(boxes) / 8.0))

    components = {
        "ocr_confidence": round(conf_component, 1),
        "image_quality": round(quality_component, 1),
        "text_size": round(size_component, 1),
        "detection_density": round(density_component, 1),
    }
    score = round(sum(components[k] * w for k, w in WEIGHTS.items()), 1)

    low_conf = [b for b in boxes if b.confidence < low_confidence_threshold]
    small = [
        b for b in boxes
        if 0 < b.char_height_px < COMFORTABLE_CHAR_HEIGHT_PX * 0.5
    ]

    findings: list[str] = []
    findings.extend(quality.issues)
    if low_conf:
        findings.append(
            f"{len(low_conf)} text region(s) were recognised with low confidence "
            f"(below {low_confidence_threshold:.0%}) and may be misread."
        )
    if small:
        findings.append(
            f"{len(small)} text region(s) are notably smaller than the rest of the "
            "label. Verify their printed height physically (Rule 7)."
        )
    if not findings:
        findings.append("No readability concerns detected by automated analysis.")

    return ReadabilityReport(
        score=score,
        components=components,
        findings=findings,
        low_confidence_boxes=low_conf,
        small_text_boxes=small,
    )
