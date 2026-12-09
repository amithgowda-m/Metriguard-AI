"""Gemini engine integration, exercised with a fake engine (no network)."""

from __future__ import annotations

from metriguard.core.enums import DeclarationField as DF
from metriguard.core.enums import ExtractionSource
from metriguard.perception.ocr_engine import OcrBox, OcrOutput, available_engines
from metriguard.pipeline import UploadedImage, run_inspection


class FakeGemini:
    name = "Gemini (fake)"

    def __init__(self, lines, fields):
        self.lines, self.fields = lines, fields

    def run(self, image, min_confidence=0.0):
        boxes = [
            OcrBox(text=t, confidence=0.95, polygon=[[0, i * 30], [400, i * 30], [400, i * 30 + 24], [0, i * 30 + 24]],
                   bbox=(0, i * 30, 400, i * 30 + 24), char_height_px=24.0, line_index=i)
            for i, t in enumerate(self.lines)
        ]
        return OcrOutput(boxes=boxes, engine=self.name, fields=dict(self.fields))


def _upload(scenarios):
    name, cat, data = scenarios[0].images[0]
    return [UploadedImage(filename=name, category=cat, data=data)]


def test_grounded_vision_fields_fill_gaps_with_provenance(scenarios):
    engine = FakeGemini(
        ["ACME TEA", "Helpline care@acmetea.in"],
        {"CONSUMER_CARE": "care@acmetea.in", "BRAND_NAME": "ACME TEA"},
    )
    outcome = run_inspection(_upload(scenarios), ocr_engine=engine)
    cand = outcome.extraction.get(DF.CONSUMER_CARE)
    assert cand is not None and "care@acmetea.in" in cand.value
    if cand.source is ExtractionSource.LLM_ASSIST:
        assert cand.ref is not None and cand.ref.ocr_index == 1


def test_vision_fields_absent_from_the_transcription_are_rejected(scenarios):
    engine = FakeGemini(["ACME TEA"], {"COUNTRY_OF_ORIGIN": "Switzerland"})
    outcome = run_inspection(_upload(scenarios), ocr_engine=engine)
    assert not outcome.extraction.has(DF.COUNTRY_OF_ORIGIN)


def test_gemini_is_offered_only_with_a_key(monkeypatch):
    from metriguard.core.config import get_settings

    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    assert "gemini" not in available_engines()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()
    assert "gemini" in available_engines()
    get_settings.cache_clear()
