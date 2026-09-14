"""Optional LLM assist for declaration extraction.

Hard architectural boundary
---------------------------
The LLM is a **perception/interpretation aid only**. It proposes candidate
field values which are then validated by the same deterministic rule engine as
regex-derived values. It is never asked "is this compliant?", and its output
never short-circuits a rule.

Concretely:

* It only fills fields the deterministic extractor left **empty**.
* Anything it contributes is tagged ``ExtractionSource.LLM_ASSIST`` and shown
  as such in the UI and in the report.
* Its confidence is capped below that of a labelled regex match, so a regex
  hit always wins.
* Every failure path degrades to the regex result - a missing key, a network
  error or a malformed response can never break an inspection.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from ..core.config import Settings, get_settings
from ..core.enums import DeclarationField as DF
from ..core.enums import ExtractionSource
from .extractor import ExtractionResult, FieldCandidate

logger = logging.getLogger(__name__)

#: LLM-sourced values never exceed this confidence, keeping them below a
#: labelled regex match (0.95) so deterministic evidence always dominates.
LLM_CONFIDENCE_CEILING = 0.80

#: Fields the assist is allowed to propose. Deliberately excludes anything
#: where a hallucinated value would be dangerous to act on.
ASSISTABLE_FIELDS: tuple[DF, ...] = (
    DF.MANUFACTURER_NAME, DF.MANUFACTURER_ADDRESS,
    DF.PACKER_NAME, DF.IMPORTER_NAME, DF.IMPORTER_ADDRESS,
    DF.GENERIC_NAME, DF.BRAND_NAME,
    DF.NET_QUANTITY, DF.RETAIL_SALE_PRICE,
    DF.MANUFACTURE_DATE, DF.BEST_BEFORE,
    DF.CONSUMER_CARE, DF.COUNTRY_OF_ORIGIN,
)

_SYSTEM_PROMPT = """You are an OCR post-processing assistant for Indian packaged-commodity labels.

You will be given raw OCR text from a product package. Your ONLY task is to
transcribe declaration values that are literally present in that text.

Strict rules:
- Copy values verbatim from the OCR text. Do NOT infer, complete or invent.
- If a field is not clearly present, return an empty string for it.
- Do NOT assess legal compliance. Do NOT comment on whether anything is missing.
- Return JSON only, matching the supplied schema.
"""

_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        f.value: {
            "type": "string",
            "description": f"Verbatim value for {f.label}, or empty string if absent.",
        }
        for f in ASSISTABLE_FIELDS
    },
    "required": [f.value for f in ASSISTABLE_FIELDS],
}


@dataclass
class LlmAssistResult:
    used: bool = False
    provider: str = "none"
    model: str = ""
    filled_fields: list[str] = field(default_factory=list)
    elapsed_ms: int = 0
    error: str = ""
    raw: dict = field(default_factory=dict)


class GeminiProvider:
    """Google Gemini via the ``google-genai`` SDK."""

    def __init__(self, api_key: str, model: str) -> None:
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self._model = model

    def propose(self, ocr_text: str) -> dict:
        from google.genai import types

        response = self._client.models.generate_content(
            model=self._model,
            contents=f"{_SYSTEM_PROMPT}\n\n--- OCR TEXT ---\n{ocr_text}",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=_RESPONSE_SCHEMA,
                temperature=0.0,
            ),
        )
        return json.loads(response.text or "{}")


def build_provider(settings: Settings | None = None):
    """Return a provider instance, or None when the assist is not configured."""
    settings = settings or get_settings()
    if not settings.llm_enabled:
        return None
    try:
        return GeminiProvider(settings.gemini_api_key, settings.model)
    except Exception:
        logger.exception("Failed to initialise the LLM provider")
        return None


def apply_llm_assist(
    result: ExtractionResult,
    ocr_text: str,
    *,
    settings: Settings | None = None,
    provider=None,
) -> LlmAssistResult:
    """Fill only the gaps the deterministic extractor left, in place.

    Returns a record of what happened for display in the evidence chain.
    Never raises: every failure degrades to the untouched regex result.
    """
    import time

    settings = settings or get_settings()
    outcome = LlmAssistResult(provider=settings.provider, model=settings.model)

    if not settings.llm_enabled:
        outcome.error = "LLM assist disabled (no provider/API key configured)."
        return outcome
    if not ocr_text.strip():
        outcome.error = "No OCR text to send."
        return outcome

    provider = provider or build_provider(settings)
    if provider is None:
        outcome.error = "LLM provider could not be initialised."
        return outcome

    started = time.perf_counter()
    try:
        proposed = provider.propose(ocr_text)
    except Exception as exc:
        logger.warning("LLM assist call failed: %s", exc)
        outcome.error = f"LLM call failed: {exc}"
        outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
        return outcome

    outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
    outcome.used = True
    outcome.raw = proposed if isinstance(proposed, dict) else {}

    for f in ASSISTABLE_FIELDS:
        # Only ever fill a gap - never overwrite deterministic evidence.
        if result.has(f):
            continue
        value = str(outcome.raw.get(f.value, "") or "").strip()
        if not value:
            continue
        # Guard against a model echoing the prompt or hallucinating prose.
        if len(value) > 200 or value.lower() in {"n/a", "none", "not present", "unknown"}:
            continue
        # Require the value to actually appear in the OCR text, which is the
        # single most effective anti-hallucination check available here.
        if not _grounded_in(value, ocr_text):
            logger.debug("Rejected ungrounded LLM value for %s: %r", f.value, value)
            continue

        result.fields[f] = FieldCandidate(
            value=value,
            normalized_value=value.lower(),
            confidence=LLM_CONFIDENCE_CEILING,
            source=ExtractionSource.LLM_ASSIST,
            ref=None,
            note=(
                f"Proposed by {settings.model} from OCR text and verified to appear "
                "in it. Not used as a compliance determination."
            ),
        )
        outcome.filled_fields.append(f.value)

    return outcome


def _grounded_in(value: str, ocr_text: str) -> bool:
    """True when the proposed value is actually traceable to the OCR text.

    Compares on alphanumerics only, so differences in spacing, punctuation and
    currency symbols do not cause a false rejection.
    """
    def squash(s: str) -> str:
        return "".join(ch for ch in s.lower() if ch.isalnum())

    needle, haystack = squash(value), squash(ocr_text)
    if not needle:
        return False
    if needle in haystack:
        return True
    # Multi-part values (e.g. "email | phone") are grounded if every part is.
    parts = [squash(p) for p in value.replace("|", " ").split() if squash(p)]
    return bool(parts) and all(p in haystack for p in parts)
