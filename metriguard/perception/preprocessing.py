"""Image preprocessing for OCR.

Coordinate integrity
--------------------
Preprocessing changes image geometry (scale, and optionally rotation for
deskew), so OCR boxes are produced in *processed* coordinates. Evidence must
be shown on the untouched original photograph, so every geometric operation is
accumulated into a single affine matrix and inverted on the way back out
(:class:`GeometricTransform`). The original array is never mutated.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import cv2
import numpy as np

logger = logging.getLogger(__name__)

#: Skew below this magnitude is not worth rotating for (and rotation would
#: introduce resampling blur for no OCR benefit).
MIN_DESKEW_DEGREES = 0.7
#: Beyond this the estimate is more likely a detection artefact than real skew.
MAX_DESKEW_DEGREES = 20.0


@dataclass(frozen=True)
class GeometricTransform:
    """Affine map from ORIGINAL image coordinates to PROCESSED coordinates."""

    matrix: np.ndarray  # 2x3 affine
    scale: float
    rotation_deg: float

    @staticmethod
    def identity() -> "GeometricTransform":
        return GeometricTransform(
            matrix=np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float64),
            scale=1.0,
            rotation_deg=0.0,
        )

    def to_original(self, points: np.ndarray) -> np.ndarray:
        """Map Nx2 points from processed space back to original space."""
        pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
        inv = cv2.invertAffineTransform(self.matrix.astype(np.float64))
        homogeneous = np.hstack([pts, np.ones((len(pts), 1))])
        return homogeneous @ inv.T


@dataclass
class PreprocessResult:
    original: np.ndarray
    processed: np.ndarray
    transform: GeometricTransform
    steps: list[str] = field(default_factory=list)
    skew_deg: float = 0.0


def _compose(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Compose two 2x3 affine transforms: apply ``a`` first, then ``b``."""
    a3 = np.vstack([a, [0, 0, 1]])
    b3 = np.vstack([b, [0, 0, 1]])
    return (b3 @ a3)[:2, :]


def estimate_skew(gray: np.ndarray) -> float:
    """Estimate text skew in degrees using the dominant near-horizontal lines.

    Returns 0.0 when no confident estimate can be made - a wrong rotation is
    far more damaging to OCR than no rotation.
    """
    try:
        edges = cv2.Canny(gray, 60, 180, apertureSize=3)
        lines = cv2.HoughLinesP(
            edges, 1, np.pi / 360, threshold=100,
            minLineLength=max(40, gray.shape[1] // 8), maxLineGap=12,
        )
        if lines is None or len(lines) == 0:
            return 0.0

        # OpenCV 4 returns (N, 1, 4); OpenCV 5 returns (N, 4).
        segments = np.asarray(lines).reshape(-1, 4)

        angles: list[float] = []
        for x1, y1, x2, y2 in segments:
            if x2 == x1:
                continue
            angle = np.degrees(np.arctan2(float(y2 - y1), float(x2 - x1)))
            # Keep only near-horizontal lines - text baselines, not borders.
            if abs(angle) <= MAX_DESKEW_DEGREES:
                angles.append(angle)

        if len(angles) < 3:
            return 0.0
        return float(np.median(angles))
    except cv2.error:  # pragma: no cover - defensive
        logger.debug("Skew estimation failed", exc_info=True)
        return 0.0


def _resize_capped(bgr: np.ndarray, max_side: int) -> tuple[np.ndarray, float]:
    """Scale so the longest side is at most ``max_side``. Never upscales."""
    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest <= max_side or longest == 0:
        return bgr, 1.0
    scale = max_side / float(longest)
    resized = cv2.resize(
        bgr, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
        interpolation=cv2.INTER_AREA,
    )
    return resized, scale


def enhance_for_ocr(bgr: np.ndarray) -> np.ndarray:
    """Photometric enhancement only - does not alter geometry.

    CLAHE on the L channel lifts local contrast on glossy packaging without
    blowing out already-bright regions the way global equalisation does.
    """
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_chan = clahe.apply(l_chan)
    enhanced = cv2.cvtColor(cv2.merge((l_chan, a_chan, b_chan)), cv2.COLOR_LAB2BGR)

    # Edge-preserving denoise, then a gentle unsharp mask to recover stroke edges.
    enhanced = cv2.bilateralFilter(enhanced, d=5, sigmaColor=50, sigmaSpace=50)
    blurred = cv2.GaussianBlur(enhanced, (0, 0), sigmaX=1.6)
    return cv2.addWeighted(enhanced, 1.5, blurred, -0.5, 0)


def preprocess(
    bgr: np.ndarray, *, max_side: int = 1600, deskew: bool = True, enhance: bool = True
) -> PreprocessResult:
    """Run the full preprocessing pipeline, preserving the original."""
    original = bgr.copy()
    steps: list[str] = []

    working, scale = _resize_capped(original, max_side)
    transform = np.array(
        [[scale, 0.0, 0.0], [0.0, scale, 0.0]], dtype=np.float64
    )
    if scale != 1.0:
        steps.append(f"Resized to max side {max_side}px (scale {scale:.3f})")

    gray = cv2.cvtColor(working, cv2.COLOR_BGR2GRAY)
    skew = estimate_skew(gray)
    rotation_applied = 0.0

    if deskew and MIN_DESKEW_DEGREES <= abs(skew) <= MAX_DESKEW_DEGREES:
        h, w = working.shape[:2]
        centre = (w / 2.0, h / 2.0)
        rot = cv2.getRotationMatrix2D(centre, skew, 1.0)

        # Expand the canvas so rotation cannot clip text off the edges.
        cos, sin = abs(rot[0, 0]), abs(rot[0, 1])
        new_w = int(h * sin + w * cos)
        new_h = int(h * cos + w * sin)
        rot[0, 2] += (new_w / 2.0) - centre[0]
        rot[1, 2] += (new_h / 2.0) - centre[1]

        working = cv2.warpAffine(
            working, rot, (new_w, new_h),
            flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE,
        )
        transform = _compose(transform, rot)
        rotation_applied = skew
        steps.append(f"Deskewed by {skew:+.2f}°")

    if enhance:
        working = enhance_for_ocr(working)
        steps.append("CLAHE contrast + bilateral denoise + unsharp mask")

    if not steps:
        steps.append("No preprocessing required")

    return PreprocessResult(
        original=original,
        processed=working,
        transform=GeometricTransform(
            matrix=transform, scale=scale, rotation_deg=rotation_applied
        ),
        steps=steps,
        skew_deg=skew,
    )
