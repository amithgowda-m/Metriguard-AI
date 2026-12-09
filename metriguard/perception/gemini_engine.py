"""Gemini vision engine.

One call per photograph to a Gemini model (default ``gemini-3.5-flash-lite``)
returns two things:

* every line of printed text with its bounding box, so the rest of the
  pipeline (evidence crops, character height, rule engine) works unchanged;
* the Legal Metrology declaration fields read directly by the model.

The model only reads the label. Compliance is still decided by the
deterministic rule engine.
"""

from __future__ import annotations

import json
import logging
import time

import cv2
import numpy as np

from ..core.config import get_settings
from .ocr_engine import OcrBox, OcrOutput

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.5-flash-lite"
ENGINE_GEMINI = "Gemini vision"

FIELD_KEYS = [
    "BRAND_NAME", "GENERIC_NAME", "NET_QUANTITY", "RETAIL_SALE_PRICE",
    "UNIT_SALE_PRICE", "MANUFACTURER_NAME", "MANUFACTURER_ADDRESS",
    "PACKER_NAME", "PACKER_ADDRESS", "IMPORTER_NAME", "IMPORTER_ADDRESS",
    "MANUFACTURE_DATE", "PACKING_DATE", "IMPORT_DATE", "BEST_BEFORE",
    "CONSUMER_CARE", "COUNTRY_OF_ORIGIN",
]

PROMPT = """You are reading a photograph of a packaged product label for an Indian
Legal Metrology inspection.

1. "lines": transcribe EVERY line of printed text exactly as printed, top to
   bottom, in its original language. Do not correct, translate or invent text.
   For each line give "box_2d" as [ymin, xmin, ymax, xmax] normalised to 0-1000.
2. "fields": the declaration values exactly as printed (copy the wording,
   e.g. "Rs. 249.00" or "500 g"). Use "" when a field is not visible.
   RETAIL_SALE_PRICE is the MRP. CONSUMER_CARE is the phone/email/address for
   complaints. Dates keep their printed form.
"""


def _schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "lines": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "box_2d": {"type": "array", "items": {"type": "integer"}},
                    },
                    "required": ["text", "box_2d"],
                },
            },
            "fields": {
                "type": "object",
                "properties": {k: {"type": "string"} for k in FIELD_KEYS},
            },
        },
        "required": ["lines", "fields"],
    }


def gemini_configured() -> bool:
    return bool(get_settings().gemini_api_key.strip())


def gemini_model() -> str:
    model = (get_settings().model or "").strip()
    return model if model.lower().startswith("gemini") else DEFAULT_MODEL


class GeminiEngine:
    """OCR + field extraction through the Gemini API."""

    name = ENGINE_GEMINI

    def __init__(self) -> None:
        from google import genai

        settings = get_settings()
        if not settings.gemini_api_key.strip():
            raise RuntimeError("GEMINI_API_KEY is not set.")
        self._client = genai.Client(api_key=settings.gemini_api_key.strip())
        self.model = gemini_model()
        self.name = f"Gemini ({self.model})"

    def run(self, image_bgr: np.ndarray, min_confidence: float = 0.0) -> OcrOutput:
        from google.genai import types

        started = time.perf_counter()
        h, w = image_bgr.shape[:2]
        ok, buf = cv2.imencode(".jpg", image_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            return OcrOutput(engine=self.name, error="Could not encode the image.")
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=[
                    types.Part.from_bytes(data=buf.tobytes(), mime_type="image/jpeg"),
                    PROMPT,
                ],
                config=types.GenerateContentConfig(
                    temperature=0,
                    response_mime_type="application/json",
                    response_schema=_schema(),
                ),
            )
            data = json.loads(response.text or "{}")
        except Exception as exc:
            logger.exception("Gemini request failed")
            return OcrOutput(
                engine=self.name,
                elapsed_ms=int((time.perf_counter() - started) * 1000),
                error=f"Gemini request failed: {exc}",
            )

        boxes: list[OcrBox] = []
        for item in data.get("lines", []) or []:
            text = str(item.get("text", "")).strip()
            box = item.get("box_2d") or []
            if not text:
                continue
            if len(box) == 4:
                y1, x1, y2, x2 = (max(0, min(1000, int(v))) for v in box)
                bx = (int(x1 * w / 1000), int(y1 * h / 1000),
                      int(np.ceil(x2 * w / 1000)), int(np.ceil(y2 * h / 1000)))
            else:
                bx = (0, 0, w, h)
            x1p, y1p, x2p, y2p = bx
            boxes.append(OcrBox(
                text=text,
                confidence=0.95,
                polygon=[[x1p, y1p], [x2p, y1p], [x2p, y2p], [x1p, y2p]],
                bbox=bx,
                char_height_px=float(max(1, y2p - y1p)),
            ))
        boxes.sort(key=lambda b: (b.bbox[1], b.bbox[0]))
        for i, b in enumerate(boxes):
            b.line_index = i

        out = OcrOutput(
            boxes=boxes, engine=self.name,
            elapsed_ms=int((time.perf_counter() - started) * 1000),
        )
        fields = data.get("fields") or {}
        out.fields = {k: str(v).strip() for k, v in fields.items()
                      if k in FIELD_KEYS and str(v).strip()}
        return out
