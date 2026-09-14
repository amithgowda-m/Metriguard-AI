# The rule engine

## Source of truth

All 22 legal rules live in one file:

```
metriguard/compliance/rules/lmpc_2011.json
```

Legal requirements exist **nowhere else** in the codebase. No rule text is embedded
in a page, a validator or a report template. This means the ruleset can be audited by
a lawyer who does not read Python, versioned independently of the code, and
downloaded from the in-app Rule Repository page.

## Rule schema

```jsonc
{
  "rule_id": "LM-PC-009",
  "legal_reference": "Rule 6(1)(e), LMPC Rules 2011",
  "title": "Retail sale price (MRP) declaration",
  "requirement": "The retail sale price of the package shall be declared.",
  "applicability": "All pre-packaged commodities, subject to the exemptions …",
  "applicability_spec": { "mode": "MANDATORY" },
  "validator": "validate_mrp_present",
  "fields": ["RETAIL_SALE_PRICE"],
  "severity": "CRITICAL",
  "category": "Price",
  "recommended_action": "Require the maximum retail price to be declared …",
  "source": "G.S.R. 202(E) dated 07.03.2011 as amended",
  "version": "LMPC-2011.2021.10.31"
}
```

`test_rule_engine.py::test_every_rule_carries_the_mandated_fields` enforces the
presence of every required key, and
`test_every_rule_has_a_registered_validator` fails the build if a rule references a
validator that does not exist — because a rule without a validator silently stops
being enforced, which is the most dangerous failure mode this system could have.

## Evaluation order

```
for each rule:
    1. resolve applicability
         NOT_APPLICABLE  → record and stop (no validation, no finding)
         HUMAN_REVIEW    → record a review item explaining the uncertainty
         MANDATORY /
         CONDITIONAL     → continue
    2. run the validator  → CheckOutcome
    3. FAIL or REQUIRES_HUMAN_REVIEW → raise a tracked finding
```

Applicability is resolved **before** validation. Evaluating a rule that does not
apply — asking a domestic biscuit pack for a country-of-origin declaration — would
manufacture a false violation.

## Applicability conditions

| Condition | True when | `None` (→ HUMAN REVIEW) when |
| --- | --- | --- |
| `is_imported` | Importer text, or a non-Indian country named | — |
| `has_net_quantity` | A net quantity was extracted | — |
| `has_mrp` | A price was extracted | — |
| `has_mrp_or_quantity` | Either was extracted | — |
| `is_perishable` | Classified Food or Cosmetic | Category is `UNKNOWN` or low-confidence |
| `unit_price_applicable` | Pack is not exactly 1 base unit | Quantity or price unparseable |
| `has_ecommerce_listing` | A listing screenshot was supplied | — |

A condition returning `None` is the system saying *"I cannot tell whether this rule
applies, so I will not pretend to."*

## Check results

| Result | Meaning | Raises a finding? | Score credit |
| --- | --- | --- | --- |
| `PASS` | Requirement satisfied | No | 1.0 |
| `FAIL` | Deterministically not satisfied | Yes | 0.0 |
| `REQUIRES_HUMAN_REVIEW` | Cannot be determined reliably | Yes (as a review item) | 0.5 |
| `WARNING` | Minor concern | No | 0.5 |
| `NOT_APPLICABLE` | Rule does not apply | No | excluded |

`REQUIRES_HUMAN_REVIEW` is a first-class outcome, not a fallback. It is the correct
answer whenever automated determination would be unreliable, and it earns **half**
score credit because an open question is not a proven defect.

## Severity

| Severity | Penalty weight | Typical use |
| --- | --- | --- |
| CRITICAL | 30 | Missing MRP, missing manufacturer identity, expired goods |
| HIGH | 20 | Missing date, missing consumer care, listing inconsistency |
| MEDIUM | 10 | Format defects, non-standard units, readability |
| LOW | 4 | Unit sale price, width ratio, placement |
| INFO | 0 | Advisory only |

A validator may override the rule's default severity via `severity_override` — for
example, a `Best Before` date that has already passed is escalated to CRITICAL
regardless of the rule's baseline.

## Scoring methodology

```
overall = 0.40 × completeness
        + 0.25 × content
        + 0.20 × readability
        + 0.15 × consistency
        − severity_penalty
```

Where `severity_penalty = Σ min(12, severity.weight × 0.4)` over failed checks, so a
single CRITICAL failure cannot be averaged away by many trivial passes.

Component scores are computed over **assessed checks only** — rules the applicability
engine excluded never count against a product.

## Verdicts

| Verdict | Condition |
| --- | --- |
| `NON_COMPLIANT` | Any failure of MEDIUM severity or worse |
| `REVIEW_REQUIRED` | Only LOW/INFO failures, or any review items, or score < 70 |
| `COMPLIANT` | No failures, no review items, score ≥ 70 |
| `INCONCLUSIVE` | No rule could be assessed |

A lone LOW-severity failure deliberately does **not** produce `NON_COMPLIANT`. A
missing unit sale price is a matter for advice, not an enforcement conclusion, and
labelling it "non-compliant" would erode the credibility of the verdict where it
matters.

## Adding a rule

1. Append the rule object to `lmpc_2011.json` with a real `legal_reference` and `source`
2. Write `validate_<name>(ctx) -> CheckOutcome` in `validators.py`
3. Register it in the `VALIDATORS` dict
4. Add a test asserting both the pass and fail paths

Nothing else changes. The rule browser, reports, analytics and dashboards are all
driven from the ruleset.
