"""The rule engine: load the versioned ruleset, resolve applicability, validate.

The JSON ruleset is the single source of truth for legal requirements. Nothing
in the UI encodes a legal rule - it only renders what this engine produces.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.enums import Applicability, CheckResult as CR, Severity
from ..core.models import Rule as RuleModel
from .applicability import resolve_applicability
from .context import CheckOutcome, EvaluationContext
from .validators import VALIDATORS

logger = logging.getLogger(__name__)

RULES_DIR = Path(__file__).parent / "rules"
DEFAULT_RULESET = RULES_DIR / "lmpc_2011.json"


@dataclass
class RuleEvaluation:
    """One rule, its applicability, and its outcome."""

    rule: dict
    applicability: Applicability
    applicability_reason: str
    outcome: CheckOutcome

    @property
    def rule_id(self) -> str:
        return self.rule["rule_id"]

    @property
    def result(self) -> CR:
        return self.outcome.result

    @property
    def severity(self) -> Severity:
        if self.outcome.severity_override is not None:
            return self.outcome.severity_override
        try:
            return Severity(self.rule.get("severity", "MEDIUM"))
        except ValueError:
            return Severity.MEDIUM

    @property
    def title(self) -> str:
        return self.rule.get("title", self.rule_id)

    @property
    def legal_reference(self) -> str:
        return self.rule.get("legal_reference", "")


@dataclass
class EngineResult:
    evaluations: list[RuleEvaluation] = field(default_factory=list)
    ruleset_version: str = ""
    errors: list[str] = field(default_factory=list)

    @property
    def failures(self) -> list[RuleEvaluation]:
        return [e for e in self.evaluations if e.result is CR.FAIL]

    @property
    def reviews(self) -> list[RuleEvaluation]:
        return [e for e in self.evaluations if e.result is CR.REQUIRES_HUMAN_REVIEW]

    @property
    def findings(self) -> list[RuleEvaluation]:
        """Everything that warrants a tracked violation record, worst first."""
        items = [e for e in self.evaluations if e.outcome.is_violation]
        return sorted(
            items,
            key=lambda e: (e.severity.rank, 0 if e.result is CR.FAIL else 1),
        )

    @property
    def applicable(self) -> list[RuleEvaluation]:
        return [e for e in self.evaluations if e.result is not CR.NOT_APPLICABLE]


@lru_cache(maxsize=4)
def load_ruleset(path: str | None = None) -> dict:
    """Load and cache the versioned ruleset JSON."""
    target = Path(path) if path else DEFAULT_RULESET
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)

    missing = [
        r.get("rule_id", "<no id>")
        for r in data.get("rules", [])
        if r.get("validator") not in VALIDATORS
    ]
    if missing:
        # Loud, because a rule without a validator silently stops being enforced.
        logger.error("Rules with no registered validator: %s", ", ".join(missing))
    return data


def get_rules(path: str | None = None) -> list[dict]:
    return load_ruleset(path).get("rules", [])


def get_rule(rule_id: str, path: str | None = None) -> dict | None:
    return next((r for r in get_rules(path) if r["rule_id"] == rule_id), None)


def evaluate(ctx: EvaluationContext, *, ruleset_path: str | None = None) -> EngineResult:
    """Evaluate every rule in the ruleset against one inspection context."""
    ruleset = load_ruleset(ruleset_path)
    result = EngineResult(ruleset_version=ruleset.get("version", ""))

    for rule in ruleset.get("rules", []):
        rule_id = rule.get("rule_id", "<unknown>")
        try:
            applicability, reason = resolve_applicability(
                rule.get("applicability_spec", {}), ctx
            )

            if applicability is Applicability.NOT_APPLICABLE:
                result.evaluations.append(
                    RuleEvaluation(
                        rule=rule, applicability=applicability, applicability_reason=reason,
                        outcome=CheckOutcome(
                            result=CR.NOT_APPLICABLE, reason=reason, confidence=0.0
                        ),
                    )
                )
                continue

            if applicability is Applicability.HUMAN_REVIEW:
                result.evaluations.append(
                    RuleEvaluation(
                        rule=rule, applicability=applicability, applicability_reason=reason,
                        outcome=CheckOutcome(
                            result=CR.REQUIRES_HUMAN_REVIEW,
                            reason=(
                                f"Whether this rule applies could not be determined "
                                f"automatically. {reason}"
                            ),
                            expected=rule.get("requirement", ""),
                            detected="Applicability undetermined",
                            confidence=0.30,
                        ),
                    )
                )
                continue

            validator = VALIDATORS.get(rule.get("validator", ""))
            if validator is None:
                result.errors.append(f"{rule_id}: no validator registered")
                continue

            outcome = validator(ctx)
            result.evaluations.append(
                RuleEvaluation(
                    rule=rule, applicability=applicability,
                    applicability_reason=reason, outcome=outcome,
                )
            )

        except Exception as exc:
            # One broken rule must never abort the whole inspection.
            logger.exception("Rule %s raised during evaluation", rule_id)
            result.errors.append(f"{rule_id}: {exc}")
            result.evaluations.append(
                RuleEvaluation(
                    rule=rule, applicability=Applicability.HUMAN_REVIEW,
                    applicability_reason="Evaluation error",
                    outcome=CheckOutcome(
                        result=CR.REQUIRES_HUMAN_REVIEW,
                        reason=(
                            f"This check could not be completed automatically due to an "
                            f"internal error ({exc}). Assess this requirement manually."
                        ),
                        expected=rule.get("requirement", ""),
                        detected="Check failed to execute",
                        confidence=0.0,
                    ),
                )
            )

    return result


def sync_rules_to_db(session: Session, *, ruleset_path: str | None = None) -> int:
    """Mirror the JSON ruleset into the ``rules`` table. Returns rows written."""
    ruleset = load_ruleset(ruleset_path)
    version = ruleset.get("version", "")
    existing = {
        r.rule_id: r for r in session.execute(select(RuleModel)).scalars()
    }

    written = 0
    for rule in ruleset.get("rules", []):
        row = existing.get(rule["rule_id"])
        fields = dict(
            legal_reference=rule.get("legal_reference", ""),
            title=rule.get("title", ""),
            requirement=rule.get("requirement", ""),
            applicability=rule.get("applicability", ""),
            validation=rule.get("validator", ""),
            severity=rule.get("severity", Severity.MEDIUM.value),
            source=rule.get("source", ""),
            version=rule.get("version", version),
            category=rule.get("category", ""),
            is_active=True,
        )
        if row is None:
            session.add(RuleModel(rule_id=rule["rule_id"], **fields))
            written += 1
        else:
            for key, value in fields.items():
                setattr(row, key, value)
            written += 1

    session.flush()
    return written
