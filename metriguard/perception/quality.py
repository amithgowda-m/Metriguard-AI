"""Image quality metrics.

These feed the machine-generated readability indicator. They are engineering
heuristics, NOT statutory measurements - Rule 9(1)(a) requires declarations to
be "legible and prominent", which is ultimately a human judgement made against
the physical package.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import cv2
import numpy as np

#: Variance-of-Laplacian at or above this reads as sharp for label photography.
SHARP_LAPLACIAN_VAR = 350.0
#: RMS contrast at or above this is comfortable for OCR.
GOOD_RMS_CONTRAST = 60.0


@dataclass
class QualityMetrics:
    blur_score: float           # 0-100, higher = sharper
    contrast_score: float       # 0-100
    brightness_score: float     # 0-100, penalises both dark and blown-out
    skew_penalty: float         # 0-100, higher = less skewed
    quality_score: float        # 0-100 composite
    raw_laplacian_var: float
    raw_rms_contrast: float
    raw_mean_brightness: float
    skew_deg: float

    def as_dict(self) -> dict:
        return asdict(self)

    @property
    def verdict(self) -> str:
        if self.quality_score >= 75:
            return "Good"
        if self.quality_score >= 55:
            return "Acceptable"
        if self.quality_score >= 35:
            return "Poor"
        return "Very Poor"

    @property
    def issues(self) -> list[str]:
        """Actionable, human-readable problems with this photograph."""
        out: list[str] = []
        if self.blur_score < 45:
            out.append("Image appears blurred - hold the camera steady and refocus.")
        if self.contrast_score < 45:
            out.append("Low contrast between text and background.")
        if self.raw_mean_brightness < 60:
            out.append("Image is underexposed - add more light.")
        elif self.raw_mean_brightness > 205:
            out.append("Image is overexposed - reduce glare or flash.")
        if abs(self.skew_deg) > 5:
            out.append(f"Label is skewed by about {abs(self.skew_deg):.1f}° - shoot square-on.")
        return out


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return float(max(low, min(high, value)))


def compute_quality(bgr: np.ndarray, skew_deg: float = 0.0) -> QualityMetrics:
    """Compute quality metrics for a BGR image."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # Sharpness: variance of the Laplacian, the standard focus measure.
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    blur_score = _clamp(100.0 * min(1.0, lap_var / SHARP_LAPLACIAN_VAR))

    # Contrast: RMS contrast (standard deviation of intensity).
    rms = float(gray.std())
    contrast_score = _clamp(100.0 * min(1.0, rms / GOOD_RMS_CONTRAST))

    # Brightness: triangular score peaking at mid-grey (~128).
    mean_b = float(gray.mean())
    brightness_score = _clamp(100.0 * (1.0 - abs(mean_b - 128.0) / 128.0))

    # Skew: full marks up to 2°, decaying to zero by 20°.
    skew_abs = abs(float(skew_deg))
    skew_penalty = _clamp(100.0 * (1.0 - max(0.0, skew_abs - 2.0) / 18.0))

    quality = (
        0.40 * blur_score
        + 0.30 * contrast_score
        + 0.20 * brightness_score
        + 0.10 * skew_penalty
    )

    return QualityMetrics(
        blur_score=round(blur_score, 1),
        contrast_score=round(contrast_score, 1),
        brightness_score=round(brightness_score, 1),
        skew_penalty=round(skew_penalty, 1),
        quality_score=round(_clamp(quality), 1),
        raw_laplacian_var=round(lap_var, 1),
        raw_rms_contrast=round(rms, 1),
        raw_mean_brightness=round(mean_b, 1),
        skew_deg=round(float(skew_deg), 2),
    )


def region_contrast(bgr: np.ndarray, bbox: tuple[int, int, int, int]) -> float:
    """Michelson-style contrast inside one bounding box, scaled 0-100.

    Used by LM-PC-018 (Rule 9(1)(b)) as an indicator of whether price and
    quantity numerals contrast conspicuously with their background. Otsu
    separates ink from substrate within the crop.
    """
    x1, y1, x2, y2 = bbox
    h, w = bgr.shape[:2]
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, x2), min(h, y2)
    if x2 <= x1 or y2 <= y1:
        return 0.0

    crop = cv2.cvtColor(bgr[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    if crop.size == 0:
        return 0.0

    threshold, _ = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    dark = crop[crop <= threshold]
    light = crop[crop > threshold]
    if dark.size == 0 or light.size == 0:
        return 0.0

    ink, substrate = float(dark.mean()), float(light.mean())
    denominator = substrate + ink
    if denominator <= 0:
        return 0.0
    michelson = (substrate - ink) / denominator
    return _clamp(michelson * 100.0)
