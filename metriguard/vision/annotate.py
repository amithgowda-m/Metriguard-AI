"""Image annotation and evidence cropping.

Annotations are drawn on a copy of the ORIGINAL photograph so what an inspector
sees in the evidence chain is the real package, not a preprocessed derivative.
"""

from __future__ import annotations

import cv2
import numpy as np

from ..core.enums import Severity

#: BGR colours tuned to stay legible over typical packaging.
COLOR_DEFAULT = (0, 170, 255)     # amber
COLOR_HIGHLIGHT = (0, 215, 255)   # bright amber
COLOR_PASS = (80, 200, 80)        # green
COLOR_FAIL = (60, 60, 235)        # red
COLOR_REVIEW = (0, 190, 255)      # orange

SEVERITY_COLORS: dict[Severity, tuple[int, int, int]] = {
    Severity.CRITICAL: (60, 60, 235),
    Severity.HIGH: (40, 110, 245),
    Severity.MEDIUM: (0, 190, 255),
    Severity.LOW: (80, 200, 120),
    Severity.INFO: (190, 190, 190),
}


def _scaled_thickness(image: np.ndarray, base: int = 2) -> int:
    """Keep stroke weight visually consistent across image resolutions."""
    return max(base, int(round(max(image.shape[:2]) / 700.0)) * base)


def draw_boxes(
    image_bgr: np.ndarray,
    boxes,
    *,
    highlight_index: int | None = None,
    labels: bool = True,
) -> np.ndarray:
    """Draw every OCR polygon, emphasising one box when requested."""
    canvas = image_bgr.copy()
    thickness = _scaled_thickness(canvas, 1)

    for i, box in enumerate(boxes):
        is_focus = highlight_index is not None and i == highlight_index
        colour = COLOR_HIGHLIGHT if is_focus else COLOR_DEFAULT
        stroke = thickness * (3 if is_focus else 1)

        polygon = np.asarray(box.polygon, dtype=np.int32).reshape(-1, 1, 2)
        cv2.polylines(canvas, [polygon], True, colour, stroke, lineType=cv2.LINE_AA)

        if is_focus:
            # Dim everything except the focused region so the eye goes to it.
            overlay = canvas.copy()
            mask = np.zeros(canvas.shape[:2], dtype=np.uint8)
            cv2.fillPoly(mask, [polygon], 255)
            overlay[mask == 0] = (overlay[mask == 0] * 0.45).astype(np.uint8)
            canvas = overlay

        if labels and is_focus:
            x1, y1 = box.bbox[0], box.bbox[1]
            _draw_tag(canvas, f"#{i}  {box.confidence:.0%}", (x1, y1), colour)

    return canvas


def _draw_tag(
    canvas: np.ndarray, text: str, anchor: tuple[int, int], colour: tuple[int, int, int]
) -> None:
    """Draw a filled label chip above ``anchor``, clamped inside the image."""
    scale = max(0.45, min(1.1, max(canvas.shape[:2]) / 1400.0))
    thickness = max(1, int(round(scale * 2)))
    (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)

    x, y = anchor
    y = max(th + baseline + 4, y)
    x = min(max(0, x), max(0, canvas.shape[1] - tw - 8))

    cv2.rectangle(
        canvas, (x, y - th - baseline - 4), (x + tw + 8, y), colour, cv2.FILLED
    )
    cv2.putText(
        canvas, text, (x + 4, y - baseline - 2),
        cv2.FONT_HERSHEY_SIMPLEX, scale, (20, 20, 20), thickness, cv2.LINE_AA,
    )


def crop_evidence(
    image_bgr: np.ndarray,
    bbox: tuple[int, int, int, int],
    *,
    padding_ratio: float = 0.35,
    min_padding_px: int = 14,
    draw_outline: bool = True,
) -> np.ndarray:
    """Crop the region around ``bbox`` with context padding.

    Context matters for enforcement: a crop of just "249.00" proves nothing,
    whereas one showing "MRP Rs. 249.00 (incl. of all taxes)" is evidence.
    """
    h, w = image_bgr.shape[:2]
    x1, y1, x2, y2 = (int(v) for v in bbox)

    box_h = max(1, y2 - y1)
    box_w = max(1, x2 - x1)
    pad_y = max(min_padding_px, int(box_h * padding_ratio))
    pad_x = max(min_padding_px, int(box_w * padding_ratio * 0.5))

    cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    cx2, cy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
    if cx2 <= cx1 or cy2 <= cy1:
        return image_bgr.copy()

    crop = image_bgr[cy1:cy2, cx1:cx2].copy()

    if draw_outline:
        cv2.rectangle(
            crop,
            (x1 - cx1, y1 - cy1), (x2 - cx1, y2 - cy1),
            COLOR_HIGHLIGHT, _scaled_thickness(crop, 1) * 2, lineType=cv2.LINE_AA,
        )
    return crop


def polygon_to_original_bbox(polygon, transform) -> tuple[int, int, int, int]:
    """Map a processed-space polygon back to an axis-aligned original bbox."""
    pts = transform.to_original(np.asarray(polygon, dtype=np.float64))
    return (
        int(np.floor(pts[:, 0].min())), int(np.floor(pts[:, 1].min())),
        int(np.ceil(pts[:, 0].max())), int(np.ceil(pts[:, 1].max())),
    )


def encode_png(image_bgr: np.ndarray) -> bytes:
    """Encode a BGR array as PNG bytes for storage or display."""
    ok, buffer = cv2.imencode(".png", image_bgr)
    if not ok:
        raise ValueError("Failed to encode image as PNG")
    return buffer.tobytes()


def decode_image(data: bytes) -> np.ndarray:
    """Decode image bytes into a BGR array. Raises ValueError if unreadable."""
    array = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Unsupported or corrupt image data")
    return image
