"""Custom ML field-retrieval assist (replaces external pretrained LLM assist).

The external ``GeminiProvider`` (``google-genai``) has been removed. Field
gap-filling is now performed locally by our self-made, custom-trained
``CustomFieldRetriever`` model (``metriguard.ml.field_retriever``), with the
same grounding and non-overwriting guarantees.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from ..core.config import Settings, get_settings
from ..core.enums import DeclarationField as DF
from ..core.enums import ExtractionSource
from ..ml.field_retriever import CustomFieldRetriever, get_field_retriever
from .extractor import ExtractionResult, FieldCandidate

logger = logging.getLogger(__name__)

ML_CONFIDENCE_CEILING = 0.85

ASSISTABLE_FIELDS: tuple[DF, ...] = (
    DF.MANUFACTURER_NAME, DF.MANUFACTURER_ADDRESS,
    DF.PACKER_NAME, DF.IMPORTER_NAME, DF.IMPORTER_ADDRESS,
    DF.GENERIC_NAME, DF.BRAND_NAME,
    DF.NET_QUANTITY, DF.RETAIL_SALE_PRICE,
    DF.MANUFACTURE_DATE, DF.BEST_BEFORE,
    DF.CONSUMER_CARE, DF.COUNTRY_OF_ORIGIN,
)


@dataclass
class LlmAssistResult:
    """Audit record for custom ML field-retrieval assist."""

    used: bool = False
    provider: str = "custom_ml"
    model: str = "CustomML-FieldRetriever-v1"
    filled_fields: list[str] = field(default_factory=list)
    elapsed_ms: int = 0
    error: str = ""
    raw: dict = field(default_factory=dict)


class CustomMlFieldProvider:
    """Adapter exposing ``propose(ocr_text)`` backed by ``CustomFieldRetriever``."""

    def __init__(self, retriever: CustomFieldRetriever | None = None) -> None:
        self._retriever = retriever or get_field_retriever()

    def propose(self, ocr_text: str) -> dict:
        if self._retriever is None:
            return {}
        lines = [ln.strip() for ln in (ocr_text or "").splitlines() if ln.strip()]
        preds = self._retriever.retrieve_from_lines(lines)
        return {df.value: pred.value for df, pred in preds.items()}


def build_provider(settings: Settings | None = None):
    """Return the custom ML field provider if the model is trained."""
    retriever = get_field_retriever()
    if retriever is None:
        return None
    return CustomMlFieldProvider(retriever)


def apply_llm_assist(
    result: ExtractionResult,
    ocr_text: str,
    *,
    settings: Settings | None = None,
    provider=None,
) -> LlmAssistResult:
    """Fill only the gaps the deterministic extractor left, using custom ML."""
    settings = settings or get_settings()
    outcome = LlmAssistResult(
        provider="custom_ml",
        model="CustomML-FieldRetriever-v1",
    )

    if not ocr_text.strip():
        outcome.error = "No OCR text to analyse."
        return outcome

    provider = provider or build_provider(settings)
    if provider is None:
        outcome.error = "Custom ML field retriever model is not available."
        return outcome

    started = time.perf_counter()
    try:
        proposed = provider.propose(ocr_text)
    except Exception as exc:
        logger.warning("Custom ML field retriever failed: %s", exc)
        outcome.error = f"Custom ML field retriever failed: {exc}"
        outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
        return outcome

    outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
    outcome.used = True
    outcome.raw = proposed if isinstance(proposed, dict) else {}

    for f in ASSISTABLE_FIELDS:
        if result.has(f):
            continue
        value = str(outcome.raw.get(f.value, "") or "").strip()
        if not value:
            continue
        if len(value) > 200 or value.lower() in {"n/a", "none", "not present", "unknown"}:
            continue
        if not _grounded_in(value, ocr_text):
            continue

        result.fields[f] = FieldCandidate(
            value=value,
            normalized_value=value.lower(),
            confidence=ML_CONFIDENCE_CEILING,
            source=ExtractionSource.ML_MODEL,
            ref=None,
            note=(
                f"Retrieved by {outcome.model} from OCR text and verified "
                "to appear in it."
            ),
        )
        outcome.filled_fields.append(f.value)

    return outcome


def _grounded_in(value: str, ocr_text: str) -> bool:
    """True when the proposed value is traceable to the OCR text."""
    def squash(s: str) -> str:
        return "".join(ch for ch in s.lower() if ch.isalnum())

    needle, haystack = squash(value), squash(ocr_text)
    if not needle:
        return False
    if needle in haystack:
        return True
    parts = [squash(p) for p in value.replace("|", " ").split() if squash(p)]
    return bool(parts) and all(p in haystack for p in parts)
