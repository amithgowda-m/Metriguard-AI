"""The evaluation context handed to every rule validator.

Bundling all evidence into one object keeps validators pure functions of
``(context) -> CheckOutcome``, which makes them trivially unit-testable and
keeps legal logic out of the UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field

from ..core.enums import CheckResult, DeclarationField, Severity
from ..interpretation.classifier import Classification
from ..interpretation.ecommerce import ListingComparison
from ..interpretation.extractor import ExtractionResult, PageOcr, SourceRef
from ..perception.quality import QualityMetrics
from ..vision.font_analysis import FontMeasurement, Rule7Requirement
from ..vision.readability import ReadabilityReport


@dataclass
class EvidenceRef:
    """A pointer a violation can use to reproduce its own proof."""

    image_key: str
    ocr_index: int
    bbox: tuple[int, int, int, int]
    caption: str = ""
    snippet: str = ""

    @classmethod
    def from_source(cls, ref: SourceRef | None, caption: str = "") -> "EvidenceRef | None":
        if ref is None:
            return None
        return cls(
            image_key=ref.image_key,
            ocr_index=ref.ocr_index,
            bbox=ref.bbox,
            caption=caption,
            snippet=ref.raw_text,
        )


@dataclass
class CheckOutcome:
    """The result of evaluating one rule."""

    result: CheckResult
    reason: str
    expected: str = ""
    detected: str = ""
    confidence: float = 0.0
    field: DeclarationField | None = None
    severity_override: Severity | None = None
    evidence: list[EvidenceRef] = dc_field(default_factory=list)
    details: dict = dc_field(default_factory=dict)

    @property
    def is_violation(self) -> bool:
        """FAIL and REQUIRES_HUMAN_REVIEW both raise a tracked finding.

        A review item is not an assertion of non-compliance - it is an item the
        inspector must resolve, and it carries its own status in the UI.
        """
        return self.result in (CheckResult.FAIL, CheckResult.REQUIRES_HUMAN_REVIEW)


@dataclass
class EvaluationContext:
    """Everything the rule engine knows about one inspection."""

    extraction: ExtractionResult
    classification: Classification
    readability: ReadabilityReport
    pages: list[PageOcr] = dc_field(default_factory=list)
    quality_by_image: dict[str, QualityMetrics] = dc_field(default_factory=dict)
    font_measurements: list[FontMeasurement] = dc_field(default_factory=list)
    rule7_requirement: Rule7Requirement | None = None
    contrast_by_field: dict[str, float] = dc_field(default_factory=dict)
    listing: ExtractionResult | None = None
    comparison: ListingComparison | None = None
    is_calibrated: bool = False

    # ---- convenience accessors used throughout the validators -------------- #
    @property
    def has_listing(self) -> bool:
        return self.comparison is not None and bool(
            self.listing and self.listing.fields
        )

    def value(self, f: DeclarationField) -> str:
        return self.extraction.value_of(f).strip()

    def has(self, f: DeclarationField) -> bool:
        return self.extraction.has(f)

    def confidence(self, f: DeclarationField) -> float:
        cand = self.extraction.get(f)
        return cand.confidence if cand else 0.0

    def evidence_for(self, f: DeclarationField, caption: str = "") -> list[EvidenceRef]:
        cand = self.extraction.get(f)
        ref = EvidenceRef.from_source(cand.ref if cand else None, caption)
        return [ref] if ref else []

    @property
    def all_text(self) -> str:
        return "\n".join(p.text for p in self.pages)
