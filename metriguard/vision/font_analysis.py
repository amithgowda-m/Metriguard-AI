"""Font-size analysis against Rule 7 of the LMPC Rules, 2011.

Honesty contract
----------------
A photograph does not carry physical scale. Character height measured in
**pixels** cannot be converted to **millimetres** without a calibration
reference, and asserting otherwise would manufacture violations.

So this module has exactly two modes:

``UNCALIBRATED``
    Report the pixel height, state plainly that physical size cannot be
    determined, and return ``REQUIRES_FIELD_VERIFICATION``.

``CALIBRATED``
    The inspector supplies a real package dimension. Convert px to mm, compare
    against the Rule 7 Table-I threshold for the principal display panel area,
    and clearly label the result an *automated estimate* - never a
    field-verified measurement.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

#: Rule 7, Table-I - minimum height of numerals and letters by PDP area.
#: (upper_bound_sqcm, min_height_mm, min_height_mm_when_moulded, label)
RULE7_TABLE_I: tuple[tuple[float | None, float, float, str], ...] = (
    (50.0, 1.0, 1.5, "A ≤ 50 cm²"),
    (100.0, 1.5, 3.0, "50 < A ≤ 100 cm²"),
    (500.0, 2.5, 4.0, "100 < A ≤ 500 cm²"),
    (2500.0, 4.0, 6.0, "500 < A ≤ 2500 cm²"),
    (None, 6.0, 6.0, "A > 2500 cm²"),
)

#: Rule 7(3): width shall not be less than one third of height.
MIN_WIDTH_TO_HEIGHT_RATIO = 1.0 / 3.0

#: Rule 7(3) excepts these narrow glyphs from the width requirement.
NARROW_GLYPH_EXCEPTIONS = frozenset("1iIl")


class PackageShape(StrEnum):
    RECTANGULAR = "RECTANGULAR"
    CYLINDRICAL = "CYLINDRICAL"
    OTHER = "OTHER"


class FontVerdict(StrEnum):
    COMPLIANT_ESTIMATE = "COMPLIANT_ESTIMATE"
    BELOW_THRESHOLD_ESTIMATE = "BELOW_THRESHOLD_ESTIMATE"
    REQUIRES_FIELD_VERIFICATION = "REQUIRES_FIELD_VERIFICATION"


@dataclass
class Rule7Requirement:
    pdp_area_sqcm: float
    min_height_mm: float
    band_label: str
    is_moulded: bool

    @property
    def citation(self) -> str:
        return "Rule 7(2) read with Table-I, LMPC Rules 2011"


def pdp_area_sqcm(
    shape: PackageShape,
    *,
    height_cm: float = 0.0,
    width_cm: float = 0.0,
    diameter_cm: float = 0.0,
    total_surface_sqcm: float = 0.0,
) -> float:
    """Compute principal display panel area per Rule 7(4).

    * rectangular  - height × width of the panel side
    * cylindrical  - 40% of (height × circumference)
    * other        - 40% of total surface area
    """
    if shape is PackageShape.RECTANGULAR:
        return max(0.0, height_cm * width_cm)
    if shape is PackageShape.CYLINDRICAL:
        circumference = math.pi * max(0.0, diameter_cm)
        return max(0.0, 0.40 * height_cm * circumference)
    return max(0.0, 0.40 * total_surface_sqcm)


def required_height_mm(area_sqcm: float, *, moulded: bool = False) -> Rule7Requirement:
    """Look up the Rule 7 Table-I minimum character height for a PDP area."""
    for upper, normal_mm, moulded_mm, label in RULE7_TABLE_I:
        if upper is None or area_sqcm <= upper:
            return Rule7Requirement(
                pdp_area_sqcm=round(area_sqcm, 2),
                min_height_mm=moulded_mm if moulded else normal_mm,
                band_label=label,
                is_moulded=moulded,
            )
    # Unreachable: the final row has an open upper bound.
    raise AssertionError("Rule 7 Table-I lookup fell through")


@dataclass
class FontMeasurement:
    """Result of assessing one text region against Rule 7."""

    text: str
    char_height_px: float
    avg_char_width_px: float
    verdict: FontVerdict
    mm_per_px: float | None = None
    estimated_height_mm: float | None = None
    requirement: Rule7Requirement | None = None
    width_ratio: float = 0.0
    width_ratio_ok: bool | None = None
    explanation: str = ""

    @property
    def is_calibrated(self) -> bool:
        return self.mm_per_px is not None

    @property
    def shortfall_mm(self) -> float | None:
        if self.estimated_height_mm is None or self.requirement is None:
            return None
        return round(self.requirement.min_height_mm - self.estimated_height_mm, 2)


def calibration_from_known_width(
    image_width_px: int, package_width_mm: float
) -> float | None:
    """Derive mm-per-pixel from a known physical width spanning the image.

    This assumes the photographed face spans the full image width. It is an
    approximation and every result derived from it is labelled an estimate.
    """
    if image_width_px <= 0 or package_width_mm <= 0:
        return None
    return package_width_mm / float(image_width_px)


def assess_font(
    *,
    text: str,
    char_height_px: float,
    avg_char_width_px: float,
    mm_per_px: float | None = None,
    requirement: Rule7Requirement | None = None,
) -> FontMeasurement:
    """Assess one OCR text region against Rule 7(2) and 7(3)."""
    ratio = (avg_char_width_px / char_height_px) if char_height_px > 0 else 0.0

    # Rule 7(3) exempts '1', 'i', 'I' and 'l'. A string made only of those
    # glyphs cannot fail the width check.
    stripped = "".join(ch for ch in text if not ch.isspace())
    only_narrow = bool(stripped) and all(ch in NARROW_GLYPH_EXCEPTIONS for ch in stripped)
    ratio_ok = None if only_narrow else ratio >= MIN_WIDTH_TO_HEIGHT_RATIO

    if mm_per_px is None or requirement is None:
        return FontMeasurement(
            text=text,
            char_height_px=round(char_height_px, 2),
            avg_char_width_px=round(avg_char_width_px, 2),
            verdict=FontVerdict.REQUIRES_FIELD_VERIFICATION,
            width_ratio=round(ratio, 3),
            width_ratio_ok=ratio_ok,
            explanation=(
                f"Estimated character height: {char_height_px:.1f} pixels. "
                "Physical size cannot be reliably determined from this image because "
                "no physical calibration reference was supplied. "
                "Field verification with a calibrated instrument is required."
            ),
        )

    height_mm = char_height_px * mm_per_px
    meets = height_mm >= requirement.min_height_mm
    verdict = (
        FontVerdict.COMPLIANT_ESTIMATE if meets else FontVerdict.BELOW_THRESHOLD_ESTIMATE
    )

    explanation = (
        f"Automated estimate: {char_height_px:.1f} px × {mm_per_px:.4f} mm/px "
        f"≈ {height_mm:.2f} mm. Rule 7 Table-I requires at least "
        f"{requirement.min_height_mm:.1f} mm for a principal display panel of "
        f"{requirement.pdp_area_sqcm:.0f} cm² ({requirement.band_label})"
        + (" for blown/formed/moulded declarations" if requirement.is_moulded else "")
        + ". This is an automated estimate derived from a user-supplied calibration, "
        "not a field-verified measurement."
    )

    return FontMeasurement(
        text=text,
        char_height_px=round(char_height_px, 2),
        avg_char_width_px=round(avg_char_width_px, 2),
        verdict=verdict,
        mm_per_px=mm_per_px,
        estimated_height_mm=round(height_mm, 2),
        requirement=requirement,
        width_ratio=round(ratio, 3),
        width_ratio_ok=ratio_ok,
        explanation=explanation,
    )
