"""Plotly chart builders.

Every chart is driven by database queries - nothing here is hard-coded.
A shared layout keeps the visual system consistent across pages.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .theme import (
    BORDER, BRAND, CHART_SEQUENCE, INK, MUTED, SEVERITY_COLORS, VERDICT_COLORS,
)

_FONT = dict(family="system-ui, -apple-system, Segoe UI, sans-serif", size=12, color=INK)


def _style(fig: go.Figure, height: int = 320, showlegend: bool = False) -> go.Figure:
    fig.update_layout(
        height=height,
        showlegend=showlegend,
        margin=dict(l=10, r=10, t=34, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=_FONT,
        # Plotly 7 renders a literal "undefined" when a title has styling but no text.
        title=dict(
            text=fig.layout.title.text or "", font=dict(size=13.5, color=INK),
            x=0, xanchor="left",
        ),
        hoverlabel=dict(bgcolor="white", bordercolor=BORDER, font_size=12),
        # Top-right keeps the legend clear of the x-axis title.
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    title_text=""),
    )
    fig.update_xaxes(showgrid=False, linecolor=BORDER, tickfont=dict(size=11, color=MUTED))
    fig.update_yaxes(
        gridcolor="#EDF0F3", zeroline=False, linecolor="rgba(0,0,0,0)",
        tickfont=dict(size=11, color=MUTED),
    )
    return fig


def empty_figure(message: str = "No data available yet") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message, showarrow=False,
        font=dict(size=13, color=MUTED), x=0.5, y=0.5, xref="paper", yref="paper",
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _style(fig, height=250)


def inspection_trend(df: pd.DataFrame, title: str = "Inspection activity") -> go.Figure:
    """Daily inspection counts, split by verdict."""
    if df.empty:
        return empty_figure("No inspections recorded yet")

    pivot = (
        df.assign(day=pd.to_datetime(df["created_at"]).dt.date)
        .groupby(["day", "verdict"], observed=True)
        .size()
        .reset_index(name="count")
    )
    fig = px.area(
        pivot, x="day", y="count", color="verdict",
        color_discrete_map=VERDICT_COLORS, title=title,
    )
    fig.update_traces(line=dict(width=1.6), opacity=0.82)
    fig.update_layout(xaxis_title=None, yaxis_title="Inspections")
    return _style(fig, height=320, showlegend=True)


def compliance_distribution(df: pd.DataFrame) -> go.Figure:
    """Donut of inspection verdicts."""
    if df.empty:
        return empty_figure("No verdicts recorded yet")

    counts = df["verdict"].value_counts().reset_index()
    counts.columns = ["verdict", "count"]
    fig = px.pie(
        counts, names="verdict", values="count", hole=0.58,
        color="verdict", color_discrete_map=VERDICT_COLORS,
        title="Compliance distribution",
    )
    fig.update_traces(
        textposition="outside",
        texttemplate="%{label}<br>%{value} (%{percent})",
        textfont=dict(size=11),
    )
    return _style(fig, height=330)


def severity_distribution(df: pd.DataFrame) -> go.Figure:
    """Findings by severity, ordered most severe first."""
    if df.empty:
        return empty_figure("No findings recorded yet")

    order = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    counts = df["severity"].value_counts().reindex(order).fillna(0).reset_index()
    counts.columns = ["severity", "count"]
    counts = counts[counts["count"] > 0]

    fig = px.bar(
        counts, x="severity", y="count", color="severity",
        color_discrete_map=SEVERITY_COLORS, title="Findings by severity",
        text="count",
    )
    fig.update_traces(textposition="outside", textfont=dict(size=11))
    fig.update_layout(xaxis_title=None, yaxis_title="Findings")
    return _style(fig, height=320)


def violations_by_rule(df: pd.DataFrame, top_n: int = 10) -> go.Figure:
    """Most frequently triggered rules."""
    if df.empty:
        return empty_figure("No findings recorded yet")

    counts = df["rule_id"].value_counts().head(top_n).reset_index()
    counts.columns = ["rule_id", "count"]
    counts = counts.sort_values("count")

    fig = px.bar(
        counts, x="count", y="rule_id", orientation="h",
        title=f"Most frequently triggered rules (top {top_n})", text="count",
    )
    fig.update_traces(marker_color=BRAND, textposition="outside", textfont=dict(size=11))
    fig.update_layout(xaxis_title="Findings", yaxis_title=None)
    return _style(fig, height=max(300, 34 * len(counts) + 90))


def violations_by_category(df: pd.DataFrame) -> go.Figure:
    """Findings grouped by rule category (Identity, Price, Readability, ...)."""
    if df.empty or "category" not in df.columns:
        return empty_figure("No findings recorded yet")

    counts = df["category"].replace("", "Uncategorised").value_counts().reset_index()
    counts.columns = ["category", "count"]

    fig = px.bar(
        counts, x="category", y="count", color="category",
        color_discrete_sequence=CHART_SEQUENCE,
        title="Findings by requirement category", text="count",
    )
    fig.update_traces(textposition="outside", textfont=dict(size=11))
    fig.update_layout(xaxis_title=None, yaxis_title="Findings")
    return _style(fig, height=330)


def product_categories(df: pd.DataFrame) -> go.Figure:
    """Inspections by product category."""
    if df.empty:
        return empty_figure("No inspections recorded yet")

    counts = df["product_category"].value_counts().reset_index()
    counts.columns = ["category", "count"]
    counts["category"] = counts["category"].str.replace("_", " ").str.title()

    fig = px.bar(
        counts, x="category", y="count", color="category",
        color_discrete_sequence=CHART_SEQUENCE,
        title="Inspections by product category", text="count",
    )
    fig.update_traces(textposition="outside", textfont=dict(size=11))
    fig.update_layout(xaxis_title=None, yaxis_title="Inspections")
    return _style(fig, height=330)


def score_components(breakdown: dict[str, float]) -> go.Figure:
    """Horizontal bars for the four published score components."""
    if not breakdown:
        return empty_figure("No score components available")

    names = list(breakdown.keys())
    values = [breakdown[n] for n in names]
    colours = [
        "#2F6F4E" if v >= 80 else "#B88400" if v >= 55 else "#B3261E" for v in values
    ]

    fig = go.Figure(
        go.Bar(
            x=values, y=names, orientation="h", marker_color=colours,
            text=[f"{v:.0f}" for v in values], textposition="outside",
            hovertemplate="%{y}: %{x:.1f}/100<extra></extra>",
        )
    )
    fig.update_layout(title="Compliance indicator components", xaxis_range=[0, 108])
    fig.update_xaxes(title="Score / 100")
    return _style(fig, height=max(230, 46 * len(names) + 95))


def readability_gauge(score: float) -> go.Figure:
    """Gauge for the machine-generated readability indicator."""
    colour = "#2F6F4E" if score >= 80 else "#B88400" if score >= 60 else "#B3261E"
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number=dict(suffix=" / 100", font=dict(size=26, color=INK)),
            gauge=dict(
                axis=dict(range=[0, 100], tickwidth=1, tickcolor=BORDER),
                bar=dict(color=colour, thickness=0.72),
                bgcolor="#F1F3F6",
                borderwidth=0,
                steps=[
                    dict(range=[0, 40], color="#FBE9E7"),
                    dict(range=[40, 60], color="#FFF4DF"),
                    dict(range=[60, 100], color="#E9F3EC"),
                ],
            ),
            title=dict(text="Readability indicator", font=dict(size=13, color=INK)),
        )
    )
    return _style(fig, height=250)


def confidence_scatter(df: pd.DataFrame) -> go.Figure:
    """Extraction confidence per declaration field."""
    if df.empty:
        return empty_figure("No declarations extracted")

    data = df.sort_values("confidence")
    colours = [
        "#2F6F4E" if c >= 0.8 else "#B88400" if c >= 0.55 else "#B3261E"
        for c in data["confidence"]
    ]
    fig = go.Figure(
        go.Bar(
            x=data["confidence"] * 100, y=data["field"], orientation="h",
            marker_color=colours,
            text=[f"{c:.0%}" for c in data["confidence"]], textposition="outside",
            hovertemplate="%{y}: %{x:.0f}%<extra></extra>",
        )
    )
    fig.update_layout(title="Extraction confidence by declaration", xaxis_range=[0, 112])
    fig.update_xaxes(title="Confidence (%)")
    return _style(fig, height=max(260, 32 * len(data) + 100))


def score_over_time(df: pd.DataFrame, title: str = "Compliance score over time") -> go.Figure:
    """Trend of a single product's compliance score across inspections."""
    if df.empty:
        return empty_figure("Not enough inspection history yet")

    data = df.sort_values("created_at")
    fig = go.Figure(
        go.Scatter(
            x=pd.to_datetime(data["created_at"]),
            y=data["compliance_score"],
            mode="lines+markers",
            line=dict(color=BRAND, width=2.4),
            marker=dict(size=9, color=BRAND),
            hovertemplate="%{x|%d %b %Y}: %{y:.0f}/100<extra></extra>",
        )
    )
    fig.update_layout(title=title, yaxis_range=[0, 105])
    fig.update_yaxes(title="Compliance indicator")
    return _style(fig, height=300)


def what_if_gauge(current: float, projected: float) -> go.Figure:
    """Gauge showing the current score and the projected score after fixes."""
    colour = "#1F7A4D" if projected >= 80 else "#B88400" if projected >= 55 else "#B3261E"
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number+delta",
            value=projected,
            delta=dict(reference=current, increasing=dict(color="#1F7A4D"),
                       valueformat=".1f"),
            number=dict(suffix=" / 100", font=dict(size=28, color=INK), valueformat=".0f"),
            gauge=dict(
                axis=dict(range=[0, 100], tickwidth=1, tickcolor=BORDER),
                bar=dict(color=colour, thickness=0.7),
                bgcolor="#F1F3F6",
                borderwidth=0,
                steps=[dict(range=[0, current], color="#E3E8EE")],
                threshold=dict(line=dict(color=INK, width=3), thickness=0.85, value=current),
            ),
            title=dict(text="Projected compliance indicator", font=dict(size=13, color=INK)),
        )
    )
    return _style(fig, height=260)


def engine_comparison(summaries: dict[str, dict]) -> go.Figure:
    """Grouped bars comparing OCR engines on the field benchmark."""
    metrics = [
        ("readable_pct", "Readable photos"),
        ("plausibility", "Text plausibility"),
        ("brand_recall", "Brand recall"),
        ("netq_accuracy", "Net qty accuracy"),
    ]
    fig = go.Figure()
    palette = {"custom": BRAND, "rapidocr": "#E0A100"}
    names = {"custom": "Custom MLP", "rapidocr": "RapidOCR"}
    for key, summary in summaries.items():
        if not summary:
            continue
        values = [summary.get(m) or 0 for m, _ in metrics]
        fig.add_bar(
            name=names.get(key, key), x=[label for _, label in metrics], y=values,
            marker_color=palette.get(key, CHART_SEQUENCE[2]),
            text=[f"{v:.0f}%" for v in values], textposition="outside",
        )
    fig.update_layout(
        barmode="group", title="Engine comparison on real photographs (%)",
        yaxis_range=[0, 112],
    )
    return _style(fig, height=340, showlegend=True)


def plausibility_histogram(df: pd.DataFrame, threshold: float) -> go.Figure:
    """Distribution of OCR text plausibility, with the reliability-gate threshold."""
    if df.empty:
        return empty_figure("No benchmark results yet")
    names = {"custom": "Custom MLP", "rapidocr": "RapidOCR"}
    fig = go.Figure()
    for key, sub in df.groupby("engine"):
        fig.add_histogram(
            x=sub["plausibility"] * 100, name=names.get(key, key), nbinsx=20, opacity=0.75,
            marker_color={"custom": BRAND, "rapidocr": "#E0A100"}.get(key, CHART_SEQUENCE[2]),
        )
    fig.add_vline(x=threshold * 100, line_dash="dash", line_color="#B3261E",
                  annotation_text="reliability gate", annotation_position="top")
    fig.update_layout(barmode="overlay", title="OCR text plausibility per photograph",
                      xaxis_title="Plausibility (%)", yaxis_title="Photographs")
    return _style(fig, height=320, showlegend=True)


def panel_mix(df: pd.DataFrame) -> go.Figure:
    """What the dataset photographs actually show."""
    if df.empty:
        return empty_figure("No benchmark results yet")
    counts = df["panel_type"].value_counts().reset_index()
    counts.columns = ["panel", "count"]
    fig = px.pie(counts, names="panel", values="count", hole=0.6,
                 color_discrete_sequence=CHART_SEQUENCE, title="What the photographs show")
    fig.update_traces(textposition="outside", texttemplate="%{label}<br>%{value}")
    return _style(fig, height=330)


def risk_scatter(df: pd.DataFrame) -> go.Figure:
    """Manufacturer risk map: score vs findings, bubble = inspections."""
    if df.empty:
        return empty_figure("Not enough inspection history yet")
    fig = px.scatter(
        df, x="avg_score", y="findings_per_inspection", size="inspections",
        color="risk_band", hover_name="entity", size_max=38,
        color_discrete_map={"High": "#B3261E", "Elevated": "#D9480F",
                            "Moderate": "#B88400", "Low": "#1F7A4D"},
        title="Risk map: compliance indicator vs findings per inspection",
    )
    fig.update_layout(xaxis_title="Mean compliance indicator", yaxis_title="Findings per inspection",
                      xaxis_range=[0, 105])
    fig = _style(fig, height=380, showlegend=True)
    fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""))
    return fig
