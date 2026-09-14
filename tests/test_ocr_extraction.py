"""Perception layer: preprocessing, coordinate integrity, OCR and quality."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from metriguard.perception.preprocessing import (
    MIN_DESKEW_DEGREES, estimate_skew, preprocess,
)
from metriguard.perception.quality import compute_quality, region_contrast
from metriguard.vision.annotate import (
    crop_evidence, decode_image, encode_png, polygon_to_original_bbox,
)
from metriguard.vision.readability import assess_readability


def _decode(data: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


# --------------------------------------------------------------------------- #
# OCR
# --------------------------------------------------------------------------- #
def test_ocr_reads_a_synthetic_label(ocr_engine, compliant_label):
    result = ocr_engine.run(preprocess(_decode(compliant_label)).processed, 0.3)

    assert result.ok
    assert len(result.boxes) >= 8
    assert result.mean_confidence > 0.8
    assert "OATS" in result.full_text.upper()


def test_every_ocr_box_carries_the_required_fields(ocr_engine, compliant_label):
    """The brief requires text, confidence, bbox and image association."""
    result = ocr_engine.run(preprocess(_decode(compliant_label)).processed, 0.3)

    for box in result.boxes:
        assert box.text.strip()
        assert 0.0 <= box.confidence <= 1.0
        x1, y1, x2, y2 = box.bbox
        assert x2 > x1 and y2 > y1
        assert len(box.polygon) == 4
        assert box.char_height_px > 0


def test_boxes_are_returned_in_reading_order(ocr_engine, compliant_label):
    result = ocr_engine.run(preprocess(_decode(compliant_label)).processed, 0.3)
    tops = [b.bbox[1] for b in result.boxes]
    assert tops == sorted(tops)


def test_confidence_threshold_filters_boxes(ocr_engine, compliant_label):
    processed = preprocess(_decode(compliant_label)).processed
    permissive = ocr_engine.run(processed, 0.0)
    strict = ocr_engine.run(processed, 0.99)
    assert len(strict.boxes) <= len(permissive.boxes)


def test_blank_image_yields_no_text_without_crashing(ocr_engine):
    blank = np.full((400, 600, 3), 255, dtype=np.uint8)
    result = ocr_engine.run(blank, 0.3)
    assert result.boxes == []
    assert not result.ok
    assert result.error == ""


# --------------------------------------------------------------------------- #
# Preprocessing and coordinate integrity
# --------------------------------------------------------------------------- #
def test_preprocessing_never_mutates_the_original(compliant_label):
    image = _decode(compliant_label)
    before = image.copy()
    preprocess(image)
    assert np.array_equal(image, before)


def test_large_images_are_capped_but_never_upscaled(compliant_label):
    image = _decode(compliant_label)
    big = cv2.resize(image, (3200, 2400))

    capped = preprocess(big, max_side=1600)
    assert max(capped.processed.shape[:2]) <= 1600
    assert capped.transform.scale < 1.0

    small = cv2.resize(image, (320, 240))
    unchanged = preprocess(small, max_side=1600)
    assert unchanged.transform.scale == 1.0


def test_skew_is_detected_and_corrected(compliant_label):
    image = _decode(compliant_label)
    h, w = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), 6.0, 1.0)
    tilted = cv2.warpAffine(image, matrix, (w, h), borderValue=(255, 255, 255))

    result = preprocess(tilted)
    assert abs(result.skew_deg) >= MIN_DESKEW_DEGREES
    assert any("Deskew" in step for step in result.steps)


def test_coordinates_map_back_to_the_original_after_deskew(ocr_engine, compliant_label):
    """Evidence must be croppable from the untouched photograph."""
    image = _decode(compliant_label)
    h, w = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), 5.0, 1.0)
    tilted = cv2.warpAffine(image, matrix, (w, h), borderValue=(255, 255, 255))

    pre = preprocess(tilted)
    result = ocr_engine.run(pre.processed, 0.3)
    assert result.boxes

    for box in result.boxes:
        x1, y1, x2, y2 = polygon_to_original_bbox(box.polygon, pre.transform)
        assert x2 > x1 and y2 > y1
        # Allow a small margin for the rotated canvas expansion.
        assert -60 <= x1 <= w + 60
        assert -60 <= y1 <= h + 60


def test_identity_transform_round_trips_exactly():
    from metriguard.perception.preprocessing import GeometricTransform

    identity = GeometricTransform.identity()
    points = np.array([[10.0, 20.0], [300.0, 450.0]])
    assert np.allclose(identity.to_original(points), points)


def test_hough_output_shape_is_handled(compliant_label):
    """OpenCV 5 changed HoughLinesP's return shape; estimate_skew must cope."""
    gray = cv2.cvtColor(_decode(compliant_label), cv2.COLOR_BGR2GRAY)
    angle = estimate_skew(gray)
    assert isinstance(angle, float)


# --------------------------------------------------------------------------- #
# Quality and readability
# --------------------------------------------------------------------------- #
def test_blurring_an_image_lowers_its_quality_score(compliant_label):
    sharp = _decode(compliant_label)
    blurred = cv2.GaussianBlur(sharp, (15, 15), 6)

    assert compute_quality(blurred).blur_score < compute_quality(sharp).blur_score


def test_brightness_score_peaks_at_mid_grey():
    """Both under- and over-exposure are penalised, symmetrically about 128."""
    def grey(level: int):
        return compute_quality(np.full((200, 200, 3), level, dtype=np.uint8))

    mid, dark, bright = grey(128), grey(30), grey(235)

    assert mid.brightness_score > dark.brightness_score
    assert mid.brightness_score > bright.brightness_score
    assert dark.brightness_score == pytest.approx(bright.brightness_score, abs=10)


def test_underexposure_and_overexposure_are_reported_to_the_user():
    dark = compute_quality(np.full((200, 200, 3), 30, dtype=np.uint8))
    bright = compute_quality(np.full((200, 200, 3), 235, dtype=np.uint8))

    assert any("underexposed" in issue for issue in dark.issues)
    assert any("overexposed" in issue for issue in bright.issues)


def test_quality_metrics_stay_within_bounds(compliant_label):
    metrics = compute_quality(_decode(compliant_label), skew_deg=3.0)
    for value in (
        metrics.blur_score, metrics.contrast_score,
        metrics.brightness_score, metrics.quality_score,
    ):
        assert 0.0 <= value <= 100.0


def test_region_contrast_distinguishes_strong_from_faint_text():
    strong = np.full((80, 300, 3), 255, dtype=np.uint8)
    cv2.putText(strong, "MRP 249", (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3)

    faint = np.full((80, 300, 3), 255, dtype=np.uint8)
    cv2.putText(faint, "MRP 249", (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (215, 215, 215), 3)

    box = (0, 0, 300, 80)
    assert region_contrast(strong, box) > region_contrast(faint, box)


def test_region_contrast_handles_degenerate_boxes(compliant_label):
    image = _decode(compliant_label)
    assert region_contrast(image, (10, 10, 10, 10)) == 0.0
    assert region_contrast(image, (-50, -50, -10, -10)) == 0.0


def test_readability_reports_zero_and_explains_when_no_text_found():
    report = assess_readability([], compute_quality(np.full((300, 300, 3), 255, np.uint8)))
    assert report.score == 0.0
    assert report.needs_field_verification
    assert "No text was detected" in report.findings[0]


def test_readability_score_is_bounded(ocr_engine, compliant_label):
    pre = preprocess(_decode(compliant_label))
    result = ocr_engine.run(pre.processed, 0.3)
    report = assess_readability(result.boxes, compute_quality(pre.processed, pre.skew_deg))

    assert 0.0 <= report.score <= 100.0
    assert report.band in {"Good", "Acceptable", "Marginal", "Poor"}


# --------------------------------------------------------------------------- #
# Evidence rendering
# --------------------------------------------------------------------------- #
def test_evidence_crop_includes_context_padding(compliant_label):
    image = _decode(compliant_label)
    crop = crop_evidence(image, (100, 100, 300, 140))
    assert crop.shape[0] > 40 and crop.shape[1] > 200


def test_evidence_crop_clamps_to_image_bounds(compliant_label):
    image = _decode(compliant_label)
    h, w = image.shape[:2]
    crop = crop_evidence(image, (w - 10, h - 10, w + 200, h + 200))
    assert crop.size > 0


def test_png_round_trip(compliant_label):
    image = _decode(compliant_label)
    restored = decode_image(encode_png(image))
    assert restored.shape == image.shape


def test_decoding_garbage_raises_a_clear_error():
    with pytest.raises(ValueError):
        decode_image(b"this is definitely not an image")
