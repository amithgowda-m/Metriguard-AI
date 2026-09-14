"""OCR engine abstraction.

Primary engine: **RapidOCR** (PP-OCRv6 ONNX via onnxruntime).

Why this engine
---------------
* Pure-Python wheel; the detection/classification/recognition ONNX models ship
  *inside* the wheel, so there is no first-run model download to fail on a cold
  Streamlit Community Cloud container.
* No ``torch``/``paddle`` dependency (EasyOCR/PaddleOCR would blow the Cloud
  resource budget) and no apt packages (Tesseract needs ``packages.txt``).
* CPU inference of a 1600px label is ~0.3s.

Tesseract is supported as an optional fallback when the host happens to provide
the binary, but is never required.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

import numpy as np

logger = logging.getLogger(__name__)

ENGINE_RAPIDOCR = "RapidOCR (PP-OCRv6 / onnxruntime)"
ENGINE_TESSERACT = "Tesseract"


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


def _polygon_to_bbox(polygon) -> tuple[int, int, int, int]:
    pts = np.asarray(polygon, dtype=np.float64).reshape(-1, 2)
    return (
        int(np.floor(pts[:, 0].min())), int(np.floor(pts[:, 1].min())),
        int(np.ceil(pts[:, 0].max())), int(np.ceil(pts[:, 1].max())),
    )


def _polygon_char_height(polygon) -> float:
    """Height of the text band, measured along the polygon's short edge.

    Using the short edge rather than the axis-aligned bbox height keeps the
    estimate correct for rotated text, where the bbox overstates height.
    """
    pts = np.asarray(polygon, dtype=np.float64).reshape(-1, 2)
    if len(pts) != 4:
        y = pts[:, 1]
        return float(y.max() - y.min())
    left = np.linalg.norm(pts[0] - pts[3])
    right = np.linalg.norm(pts[1] - pts[2])
    return float((left + right) / 2.0)


class RapidOcrEngine:
    """Thin wrapper around ``rapidocr.RapidOCR``.

    Construction loads ~32MB of ONNX models, so callers should hold a single
    instance (the Streamlit layer caches it with ``st.cache_resource``).
    """

    name = ENGINE_RAPIDOCR

    def __init__(self) -> None:
        from rapidocr import RapidOCR

        self._engine = RapidOCR()

    def run(self, image_bgr: np.ndarray, min_confidence: float = 0.0) -> OcrOutput:
        started = time.perf_counter()
        try:
            # RapidOCR expects RGB-ordered arrays.
            result = self._engine(image_bgr[:, :, ::-1])
        except Exception as exc:  # pragma: no cover - engine-level failure
            logger.exception("RapidOCR inference failed")
            return OcrOutput(
                engine=self.name,
                elapsed_ms=int((time.perf_counter() - started) * 1000),
                error=f"OCR engine failure: {exc}",
            )

        elapsed = int((time.perf_counter() - started) * 1000)
        texts = getattr(result, "txts", None) or []
        scores = getattr(result, "scores", None) or []
        polys = getattr(result, "boxes", None)
        if polys is None:
            polys = []

        boxes: list[OcrBox] = []
        for idx, (text, score, poly) in enumerate(zip(texts, scores, polys)):
            text = (text or "").strip()
            confidence = float(score)
            if not text or confidence < min_confidence:
                continue
            polygon = np.asarray(poly, dtype=np.float64).reshape(-1, 2)
            boxes.append(
                OcrBox(
                    text=text,
                    confidence=confidence,
                    polygon=polygon.tolist(),
                    bbox=_polygon_to_bbox(polygon),
                    char_height_px=round(_polygon_char_height(polygon), 2),
                    line_index=idx,
                )
            )

        # Reading order: top-to-bottom, then left-to-right.
        boxes.sort(key=lambda b: (b.bbox[1], b.bbox[0]))
        for i, box in enumerate(boxes):
            box.line_index = i

        return OcrOutput(boxes=boxes, engine=self.name, elapsed_ms=elapsed)


class TesseractEngine:
    """Optional fallback. Only usable when the tesseract binary is present."""

    name = ENGINE_TESSERACT

    def __init__(self) -> None:
        import pytesseract

        self._pt = pytesseract
        # Raises if the binary is missing, so availability is proven at init.
        self._pt.get_tesseract_version()

    def run(self, image_bgr: np.ndarray, min_confidence: float = 0.0) -> OcrOutput:
        started = time.perf_counter()
        try:
            data = self._pt.image_to_data(
                image_bgr[:, :, ::-1], output_type=self._pt.Output.DICT
            )
        except Exception as exc:  # pragma: no cover
            return OcrOutput(engine=self.name, error=str(exc))

        boxes: list[OcrBox] = []
        for i, text in enumerate(data.get("text", [])):
            text = (text or "").strip()
            conf = float(data["conf"][i]) / 100.0
            if not text or conf < min_confidence or conf < 0:
                continue
            x, y = int(data["left"][i]), int(data["top"][i])
            w, h = int(data["width"][i]), int(data["height"][i])
            polygon = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
            boxes.append(
                OcrBox(text, conf, polygon, (x, y, x + w, y + h), float(h), i)
            )

        return OcrOutput(
            boxes=boxes,
            engine=self.name,
            elapsed_ms=int((time.perf_counter() - started) * 1000),
        )


def build_engine():
    """Instantiate the best available OCR engine.

    Raises RuntimeError only when no engine at all can be constructed, which
    the UI surfaces as an explicit, actionable error rather than empty results.
    """
    try:
        return RapidOcrEngine()
    except Exception:
        logger.exception("RapidOCR unavailable; attempting Tesseract fallback")

    try:
        return TesseractEngine()
    except Exception:
        logger.exception("Tesseract fallback unavailable")

    raise RuntimeError(
        "No OCR engine could be initialised. Ensure 'rapidocr' and 'onnxruntime' "
        "are installed (see requirements.txt)."
    )
