"""Character glyph normalization and feature extraction.

Shared identically by training (``metriguard.ml.train``) and inference
(``metriguard.ml.char_ocr``) so there is zero train/serve skew.
"""

from __future__ import annotations

import cv2
import numpy as np

#: Fixed patch size for character classification.
PATCH_SIZE = 24

#: Supported character vocabulary (printable ASCII + Indian Rupee symbol).
CHAR_VOCAB: tuple[str, ...] = tuple(
    list("0123456789")
    + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    + list("abcdefghijklmnopqrstuvwxyz")
    + list(".,:/()-+%&@'\"#₹|!?")
)

FEATURE_DIM = PATCH_SIZE * PATCH_SIZE + PATCH_SIZE * 2 + 2


def extract_char_features(glyph_mask: np.ndarray) -> np.ndarray:
    """Extract a 626-d feature vector from a single character foreground mask.

    Parameters
    ----------
    glyph_mask:
        2D uint8 array where foreground ink is > 0 and background is 0.
    """
    h, w = glyph_mask.shape[:2]
    if h == 0 or w == 0:
        return np.zeros(FEATURE_DIM, dtype=np.float32)

    # Pad to square preserving aspect ratio, with a 2px margin.
    side = max(h, w)
    pad_top = (side - h) // 2 + 2
    pad_bottom = side - h - (side - h) // 2 + 2
    pad_left = (side - w) // 2 + 2
    pad_right = side - w - (side - w) // 2 + 2

    squared = cv2.copyMakeBorder(
        glyph_mask,
        pad_top, pad_bottom, pad_left, pad_right,
        cv2.BORDER_CONSTANT,
        value=0,
    )
    resized = cv2.resize(
        squared, (PATCH_SIZE, PATCH_SIZE), interpolation=cv2.INTER_AREA
    )
    norm = resized.astype(np.float32) / 255.0

    h_proj = norm.mean(axis=1)  # 24 floats
    v_proj = norm.mean(axis=0)  # 24 floats
    aspect = float(np.clip(np.log((w + 1.0) / (h + 1.0)), -3.0, 3.0))
    fill = float(np.count_nonzero(glyph_mask) / max(1, h * w))

    return np.concatenate([
        norm.ravel(),
        h_proj,
        v_proj,
        np.array([aspect, fill], dtype=np.float32),
    ])


def extract_batch_features(glyph_masks: list[np.ndarray]) -> np.ndarray:
    """Vectorized batch feature extraction for a list of glyph masks."""
    if not glyph_masks:
        return np.zeros((0, FEATURE_DIM), dtype=np.float32)
    return np.vstack([extract_char_features(m) for m in glyph_masks])
