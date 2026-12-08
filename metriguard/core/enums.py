"""Domain vocabulary shared by the database, rule engine and UI.

Every enum is a ``str`` subclass so values persist to SQLite as plain text and
survive round-tripping through JSON without custom encoders.
"""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    """Role-based access control tiers."""

    ADMIN = "ADMIN"
    SENIOR_INSPECTOR = "SENIOR_INSPECTOR"
    INSPECTOR = "INSPECTOR"
    VIEWER = "VIEWER"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").title()


#: Capability matrix. Checked via ``metriguard.core.security.can``.
ROLE_PERMISSIONS: dict[Role, set[str]] = {
    Role.ADMIN: {
        "inspection.create", "inspection.view", "inspection.delete",
        "violation.review", "violation.override", "report.generate",
        "rules.view", "rules.manage", "users.manage", "audit.view",
        "settings.manage",
    },
    Role.SENIOR_INSPECTOR: {
        "inspection.create", "inspection.view", "inspection.delete",
        "violation.review", "violation.override", "report.generate",
        "rules.view", "audit.view",
    },
    Role.INSPECTOR: {
        "inspection.create", "inspection.view",
        "violation.review", "report.generate", "rules.view",
    },
    Role.VIEWER: {"inspection.view", "rules.view"},
}


class ImageCategory(StrEnum):
    """Which face of the package an uploaded image shows."""

    FRONT = "FRONT"
    BACK = "BACK"
    SIDE = "SIDE"
    TOP = "TOP"
    BOTTOM = "BOTTOM"
    MRP_CLOSEUP = "MRP_CLOSEUP"
    ECOMMERCE_LISTING = "ECOMMERCE_LISTING"
    OTHER = "OTHER"

    @property
    def label(self) -> str:
        return {
            ImageCategory.MRP_CLOSEUP: "MRP / Label Close-up",
            ImageCategory.ECOMMERCE_LISTING: "E-Commerce Listing Screenshot",
        }.get(self, self.value.title())


class ProductCategory(StrEnum):
    """Drives which conditional declarations apply."""

    FOOD = "FOOD"
    COSMETIC = "COSMETIC"
    PERSONAL_CARE = "PERSONAL_CARE"
    HOUSEHOLD = "HOUSEHOLD"
    ELECTRONICS = "ELECTRONICS"
    STATIONERY = "STATIONERY"
    APPAREL = "APPAREL"
    OTHER = "OTHER"
    UNKNOWN = "UNKNOWN"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").title()


class DeclarationField(StrEnum):
    """The structured fields extracted from a label."""

    MANUFACTURER_NAME = "MANUFACTURER_NAME"
    MANUFACTURER_ADDRESS = "MANUFACTURER_ADDRESS"
    PACKER_NAME = "PACKER_NAME"
    PACKER_ADDRESS = "PACKER_ADDRESS"
    IMPORTER_NAME = "IMPORTER_NAME"
    IMPORTER_ADDRESS = "IMPORTER_ADDRESS"
    GENERIC_NAME = "GENERIC_NAME"
    BRAND_NAME = "BRAND_NAME"
    NET_QUANTITY = "NET_QUANTITY"
    RETAIL_SALE_PRICE = "RETAIL_SALE_PRICE"
    UNIT_SALE_PRICE = "UNIT_SALE_PRICE"
    MANUFACTURE_DATE = "MANUFACTURE_DATE"
    PACKING_DATE = "PACKING_DATE"
    IMPORT_DATE = "IMPORT_DATE"
    BEST_BEFORE = "BEST_BEFORE"
    CONSUMER_CARE = "CONSUMER_CARE"
    COUNTRY_OF_ORIGIN = "COUNTRY_OF_ORIGIN"

    @property
    def label(self) -> str:
        return {
            DeclarationField.RETAIL_SALE_PRICE: "Retail Sale Price (MRP)",
            DeclarationField.CONSUMER_CARE: "Consumer Care Details",
        }.get(self, self.value.replace("_", " ").title())


class Applicability(StrEnum):
    """Whether a rule applies to the product under inspection."""

    MANDATORY = "MANDATORY"
    CONDITIONAL = "CONDITIONAL"
    OPTIONAL = "OPTIONAL"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class CheckResult(StrEnum):
    """Outcome of a single deterministic rule evaluation."""

    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    REQUIRES_HUMAN_REVIEW = "REQUIRES_HUMAN_REVIEW"
    NOT_APPLICABLE = "NOT_APPLICABLE"

    @property
    def icon(self) -> str:
        return {
            CheckResult.PASS: "✓",
            CheckResult.FAIL: "✕",
            CheckResult.WARNING: "⚠",
            CheckResult.REQUIRES_HUMAN_REVIEW: "?",
            CheckResult.NOT_APPLICABLE: "–",
        }[self]


class Severity(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"

    @property
    def weight(self) -> int:
        """Penalty weight used by the compliance score."""
        return {
            Severity.CRITICAL: 30,
            Severity.HIGH: 20,
            Severity.MEDIUM: 10,
            Severity.LOW: 4,
            Severity.INFO: 0,
        }[self]

    @property
    def rank(self) -> int:
        """Sort order, most severe first."""
        return {
            Severity.CRITICAL: 0, Severity.HIGH: 1, Severity.MEDIUM: 2,
            Severity.LOW: 3, Severity.INFO: 4,
        }[self]


class ViolationStatus(StrEnum):
    AI_FLAGGED = "AI_FLAGGED"
    UNDER_REVIEW = "UNDER_REVIEW"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"
    REQUIRES_FIELD_VERIFICATION = "REQUIRES_FIELD_VERIFICATION"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").title()


class InspectionStatus(StrEnum):
    DRAFT = "DRAFT"
    PROCESSING = "PROCESSING"
    ANALYZED = "ANALYZED"
    UNDER_REVIEW = "UNDER_REVIEW"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

    @property
    def label(self) -> str:
        return self.value.title()


class ComplianceVerdict(StrEnum):
    """Headline outcome of an inspection. Deliberately not a legal conclusion."""

    COMPLIANT = "COMPLIANT"
    NON_COMPLIANT = "NON_COMPLIANT"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    INCONCLUSIVE = "INCONCLUSIVE"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").title()


class ExtractionSource(StrEnum):
    """Provenance of an extracted declaration value - key to the evidence chain."""

    REGEX = "REGEX"
    HEURISTIC = "HEURISTIC"
    ML_MODEL = "ML_MODEL"
    LLM_ASSIST = "LLM_ASSIST"
    MANUAL = "MANUAL"
