"""OCR engine abstraction.

Primary engine: **CustomMlOcrEngine** — a custom-trained MLP character
recognition model with OpenCV line/glyph segmentation, trained from scratch
on synthetic multi-font glyph data (``metriguard.ml.train``).

All third-party pretrained OCR models (RapidOCR / PP-OCRv6 / Tesseract) have
been removed.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from ..ml.char_ocr import ENGINE_CUSTOM_ML, CustomMlOcrEngine

logger = logging.getLogger(__name__)

ENGINE_OCR = ENGINE_CUSTOM_ML


@dataclass
class OcrBox:
    """One recognised text region, in PROCESSED-image coordinates."""

    text: str
    confidence: float
    polygon: list[list[float]]          # 4 points, clockwise from top-left
    bbox: tuple[int, int, int, int]     # axis-aligned x1, y1, x2, y2
    char_height_px: float
    line_index: int = 0

    @property
    def width(self) -> int:
        return max(0, self.bbox[2] - self.bbox[0])

    @property
    def height(self) -> int:
        return max(0, self.bbox[3] - self.bbox[1])

    @property
    def avg_char_width_px(self) -> float:
        """Mean advance width per glyph - used for the Rule 7(3) ratio check."""
        n = max(1, len(self.text.strip()))
        return self.width / n


@dataclass
class OcrOutput:
    boxes: list[OcrBox] = field(default_factory=list)
    engine: str = ""
    elapsed_ms: int = 0
    error: str = ""

    @property
    def full_text(self) -> str:
        return "\n".join(b.text for b in self.boxes)

    @property
    def mean_confidence(self) -> float:
        if not self.boxes:
            return 0.0
        return float(np.mean([b.confidence for b in self.boxes]))

    @property
    def ok(self) -> bool:
        return bool(self.boxes) and not self.error


def build_engine() -> CustomMlOcrEngine:
    """Instantiate the custom-trained ML OCR engine."""
    return CustomMlOcrEngine()
