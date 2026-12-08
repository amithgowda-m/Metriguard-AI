"""Risk-based inspection targeting.

Enforcement capacity is finite, so inspections should go where non-compliance
is most likely. This module turns the inspection history into a transparent,
explainable risk score per manufacturer (falling back to brand when the
manufacturer was not read):

=====================  ======  =============================================
Signal                 Weight  Meaning
=====================  ======  =============================================
Compliance gap          40     100 − mean compliance indicator
Severity intensity      25     CRITICAL/HIGH findings per inspection (capped)
Finding density         15     findings per inspection (capped at 5)
Repeat offences         15     the same rule breached in 2+ inspections
Recency                  5     how recently a finding was raised
=====================  ======  =============================================

The score ranks *where to look next*. It is never evidence of a violation.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

WEIGHTS = {"gap": 40, "severity": 25, "density": 15, "repeat": 15, "recency": 5}
BANDS = ((70, "High"), (50, "Elevated"), (30, "Moderate"), (0, "Low"))


def band(score: float) -> str:
    return next(label for threshold, label in BANDS if score >= threshold)


def _entity(df: pd.DataFrame) -> pd.Series:
    manufacturer = df.get("manufacturer", pd.Series("", index=df.index)).fillna("").str.strip()
    brand = df.get("brand_name", pd.Series("", index=df.index)).fillna("").str.strip()
    return manufacturer.where(manufacturer != "", brand).replace("", "Unidentified")


def risk_table(inspections: pd.DataFrame, violations: pd.DataFrame) -> pd.DataFrame:
    """One row per manufacturer/brand with its risk components and score."""
    if inspections.empty:
        return pd.DataFrame()

    insp = inspections.assign(entity=_entity(inspections))
    viol = (
        violations.assign(entity=_entity(violations))
        if not violations.empty else
        pd.DataFrame(columns=["entity", "severity", "rule_id", "inspection_id", "created_at"])
    )

    now = datetime.now(timezone.utc)
    rows = []
    for entity, group in insp.groupby("entity"):
        n = len(group)
        v = viol[viol["entity"] == entity]
        high = int(v["severity"].isin(["CRITICAL", "HIGH"]).sum()) if not v.empty else 0
        findings = len(v)
        repeat_rules = (
            v.groupby("rule_id")["inspection_id"].nunique().loc[lambda s: s >= 2].index.tolist()
            if not v.empty else []
        )
        avg_score = float(group["compliance_score"].mean())
        last = pd.to_datetime(group["created_at"]).max()
        last_ts = last.tz_localize("UTC") if last.tzinfo is None else last
        days = max(0.0, (now - last_ts.to_pydatetime()).total_seconds() / 86400)

        gap = max(0.0, 100.0 - avg_score) / 100.0
        severity = min(1.0, high / n)
        density = min(1.0, (findings / n) / 5.0)
        repeat = min(1.0, len(repeat_rules) / 2.0)
        recency = max(0.0, 1.0 - days / 90.0) if findings else 0.0

        score = (
            WEIGHTS["gap"] * gap + WEIGHTS["severity"] * severity
            + WEIGHTS["density"] * density + WEIGHTS["repeat"] * repeat
            + WEIGHTS["recency"] * recency
        )
        reasons = []
        if gap >= 0.3:
            reasons.append(f"mean indicator {avg_score:.0f}/100")
        if high:
            reasons.append(f"{high} critical/high finding(s)")
        if repeat_rules:
            reasons.append("repeat breach of " + ", ".join(repeat_rules[:3]))
        if not reasons:
            reasons.append("no material concerns recorded")

        rows.append({
            "entity": entity,
            "inspections": n,
            "avg_score": round(avg_score, 1),
            "findings": findings,
            "findings_per_inspection": round(findings / n, 2),
            "critical_high": high,
            "repeat_rules": ", ".join(repeat_rules),
            "days_since": round(days, 1),
            "risk_score": round(score, 1),
            "risk_band": band(score),
            "why": "; ".join(reasons),
            "is_demo": bool(group["is_demo"].all()) if "is_demo" in group else False,
        })

    return pd.DataFrame(rows).sort_values("risk_score", ascending=False).reset_index(drop=True)
