"""Field Benchmark - the live pipeline measured on real Indian packaging."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from metriguard.core.config import get_settings
from metriguard.dataset.benchmark import results_frame, run_benchmark, summarise
from metriguard.dataset.off_dataset import dataset_summary, load_dataset
from metriguard.perception.ocr_engine import available_engines
from metriguard.ui import charts, components as c
from metriguard.ui.state import get_ocr_engine, has_permission

ENGINE_LABEL = {"custom": "Custom MLP", "rapidocr": "RapidOCR"}


@st.cache_data(show_spinner=False, max_entries=512)
def _thumb(path: str) -> bytes:
    from metriguard.dataset.off_dataset import thumbnail
    from pathlib import Path as _P

    return thumbnail(_P(path))

c.masthead(
    "Field Benchmark",
    "The live inspection pipeline, measured on real photographs of Indian packaged "
    "products rather than on its own synthetic demo labels.",
    chips=["Open Food Facts · India", "Crowd-sourced ground truth", "Engine A/B comparison"],
)

items = load_dataset()
if not items:
    c.empty_state(
        "No dataset downloaded yet",
        "Run `python import_json_front.py` and `python import_json_back.py` in the project "
        "root to fetch real packaged-commodity photographs, then come back here.",
        icon="🗂️",
    )
    c.app_footer()
    st.stop()

summary = dataset_summary(items)
engines = available_engines()
settings = get_settings()

c.metric_row([
    ("Real photographs", summary["total"], "Downloaded with the import scripts", "#0E4749", "🖼️"),
    ("Back of pack", summary["back"], "Ingredients, nutrition, declarations", "#16676A", "🔁"),
    ("Front / packaging", summary["front"], "Branding and front panels", "#E0A100", "🏷️"),
    ("Distinct brands", summary["brands"], "From the crowd-sourced records", "#1D4ED8", "🏭"),
    ("With quantity truth", summary["with_quantity"], "Net quantity parseable", "#1F7A4D", "⚖️"),
])

st.write("")

# --------------------------------------------------------------------------- #
# Run / refresh
# --------------------------------------------------------------------------- #
with st.expander("▶ Run or refresh the benchmark", expanded=False):
    st.caption(
        "Runs every photograph through the same pipeline as a live inspection. Results "
        "are cached by image hash, so a re-run only processes new or changed photos. "
        "From the command line: `python scripts/run_benchmark.py --engine custom --engine rapidocr`."
    )
    run_cols = st.columns([1.4, 1, 1])
    chosen = run_cols[0].multiselect(
        "Engines", list(engines), default=list(engines),
        format_func=lambda k: ENGINE_LABEL.get(k, k),
    )
    force = run_cols[1].checkbox("Ignore cache", value=False)
    limit = run_cols[2].number_input("Max photos", 5, len(items), len(items), 5)
    if st.button("Run benchmark", type="primary", disabled=not has_permission("inspection.create")):
        for key in chosen:
            bar = st.progress(0.0, text=f"{ENGINE_LABEL.get(key, key)}: loading engine…")
            engine = get_ocr_engine(key)

            def _progress(i, n, item, _bar=bar, _key=key):
                _bar.progress(i / n, text=f"{ENGINE_LABEL.get(_key, _key)}: {i}/{n} · {item.title[:60]}")

            run_benchmark(items, engine, key, force=force, limit=int(limit), progress=_progress)
            bar.empty()
        st.success("Benchmark updated.", icon="✅")
        st.rerun()

frames = {key: results_frame(key, items) for key in engines}
frames = {k: v for k, v in frames.items() if not v.empty}

if not frames:
    c.empty_state(
        "No benchmark results yet",
        "Open “Run or refresh the benchmark” above, or run "
        "`python scripts/run_benchmark.py` from the command line.",
        icon="🧪",
    )
    c.app_footer()
    st.stop()

summaries = {k: summarise(v) for k, v in frames.items()}

# --------------------------------------------------------------------------- #
# Headline comparison
# --------------------------------------------------------------------------- #
c.section_header(
    "Headline results", "Per engine, over every photograph it has processed.",
    kicker="Scoreboard",
)
cols = st.columns(len(summaries))
for col, (key, s) in zip(cols, summaries.items()):
    with col:
        def _fmt(v, suffix="%"):
            return "—" if v is None else f"{v:.0f}{suffix}"
        st.markdown(
            f"""<div class="mg-card">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <div style="font-weight:800;font-size:1rem">{ENGINE_LABEL.get(key, key)}</div>
              <span class="mg-chip">{s['processed']} photos · median {s['ms']} ms</span>
            </div>
            <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:12px">
              <div><div style="font-size:1.5rem;font-weight:800">{_fmt(s['readable_pct'])}</div>
                   <div style="font-size:.7rem;color:#5B6472;font-weight:700">READABLE</div></div>
              <div><div style="font-size:1.5rem;font-weight:800">{_fmt(s['brand_recall'])}</div>
                   <div style="font-size:.7rem;color:#5B6472;font-weight:700">BRAND RECALL · n={s['brand_n']}</div></div>
              <div><div style="font-size:1.5rem;font-weight:800">{_fmt(s['netq_accuracy'])}</div>
                   <div style="font-size:.7rem;color:#5B6472;font-weight:700">NET QTY · n={s['netq_n']}</div></div>
              <div><div style="font-size:1.5rem;font-weight:800">{_fmt(s['gate_pct'])}</div>
                   <div style="font-size:.7rem;color:#5B6472;font-weight:700">GATE ENGAGED</div></div>
            </div></div>""",
            unsafe_allow_html=True,
        )

st.write("")
left, right = st.columns([1.3, 1], gap="large")
with left:
    st.plotly_chart(charts.engine_comparison(summaries), use_container_width=True)
with right:
    all_rows = pd.concat(frames.values(), ignore_index=True)
    st.plotly_chart(
        charts.plausibility_histogram(all_rows, settings.ocr_plausibility_min),
        use_container_width=True,
    )

left, right = st.columns([1, 1.3], gap="large")
best_key = max(summaries, key=lambda k: summaries[k].get("readable_pct") or 0)
best = frames[best_key]
with left:
    st.plotly_chart(charts.panel_mix(best), use_container_width=True)
    st.caption(
        f"Panel classification from the {ENGINE_LABEL.get(best_key, best_key)} OCR text. "
        "Most crowd-sourced photographs show ingredients or nutrition panels, not the "
        "statutory declaration block, which is why absence findings on a single photo must "
        "be read with care."
    )
with right:
    c.section_header("What the benchmark shows", kicker="Interpretation")
    custom = summaries.get("custom")
    rapid = summaries.get("rapidocr")
    points = []
    if custom:
        points.append(
            f"The <b>custom MLP</b> engine read <b>{custom['readable_pct']:.0f}%</b> of real photos "
            f"well enough to trust. On the rest, the reliability gate <b>refused to accuse</b> "
            f"({custom['gate_pct']:.0f}% gated) rather than flag missing declarations it simply could not see."
        )
    if rapid:
        points.append(
            f"The optional <b>RapidOCR</b> engine read <b>{rapid['readable_pct']:.0f}%</b> of photos, "
            f"recovering the brand in <b>{(rapid['brand_recall'] or 0):.0f}%</b> of cases. "
            "Real-world packaging is glossy, curved and multi-script, so a pretrained detector helps."
        )
    if custom and rapid:
        points.append(
            "Both engines feed the <b>same</b> deterministic rule engine, so any accuracy gap "
            "comes from perception and never from the legal logic."
        )
    points.append(
        "Ground truth is crowd-sourced and photos are mostly not of the declaration panel, so "
        "these numbers are a <b>lower bound</b> on in-field performance with a guided capture."
    )
    st.markdown(
        "<div class='mg-card'>" + "".join(
            f"<div style='font-size:.84rem;line-height:1.6;margin-bottom:8px'>• {p}</div>"
            for p in points
        ) + "</div>",
        unsafe_allow_html=True,
    )

st.divider()

# --------------------------------------------------------------------------- #
# Gallery
# --------------------------------------------------------------------------- #
c.section_header(
    "Product gallery", "Every photograph with what each engine read. Load any product into "
    "a live inspection.", kicker="Explore",
)
by_id = {it.item_id: it for it in items}
g_cols = st.columns([1.6, 1, 1, 1])
query = g_cols[0].text_input("Search", placeholder="brand or product", key="bm_query")
view_key = g_cols[1].selectbox(
    "Engine", list(frames), format_func=lambda k: ENGINE_LABEL.get(k, k),
    index=list(frames).index(best_key), key="bm_engine",
)
panel_opts = ["All"] + sorted(frames[view_key]["panel_type"].dropna().unique().tolist())
panel_sel = g_cols[2].selectbox("Panel type", panel_opts, key="bm_panel")
only_ok = g_cols[3].selectbox("Show", ["All", "Readable only", "Gated only"], key="bm_show")

view = frames[view_key].copy()
if query:
    q = query.lower()
    view = view[(view["product"].str.lower().str.contains(q, na=False))
                | (view["brand"].str.lower().str.contains(q, na=False))]
if panel_sel != "All":
    view = view[view["panel_type"] == panel_sel]
if only_ok == "Readable only":
    view = view[~view["gate_tripped"].astype(bool)]
elif only_ok == "Gated only":
    view = view[view["gate_tripped"].astype(bool)]

page_size = 12
pages = max(1, (len(view) + page_size - 1) // page_size)
page_no = st.number_input("Page", 1, pages, 1, key="bm_page") if pages > 1 else 1
chunk = view.iloc[(page_no - 1) * page_size: page_no * page_size]
st.caption(f"{len(view)} photograph(s)")

for start in range(0, len(chunk), 4):
    cols = st.columns(4)
    for col, (_, row) in zip(cols, chunk.iloc[start:start + 4].iterrows()):
        item = by_id.get(row["item_id"])
        if item is None:
            continue
        with col:
            st.image(_thumb(str(item.image_path)), use_container_width=True)
            tick = {True: "✅", False: "❌", None: "—"}
            brand_ok = row["brand_read"] if pd.notna(row["brand_read"]) else None
            netq_ok = row["netq_match"] if pd.notna(row["netq_match"]) else None
            gate = (
                "<span class='mg-badge' style='background:#5B6472'>Gated</span>"
                if row["gate_tripped"] else
                f"<span class='mg-badge' style='background:#1F7A4D'>{row['plausibility']:.0%} readable</span>"
            )
            st.markdown(
                f"""<div class="mg-gcard">
                <div class="mg-gtitle">{escape(item.title)}</div>
                <div class="mg-gmeta">{escape(row['panel_type'] or '—')} · {gate}</div>
                <div class="mg-gmeta">{tick[brand_ok]} brand &nbsp; {tick[netq_ok]} qty
                  <b>{escape(str(row['netq_extracted'] or '—'))}</b> vs {escape(item.net_quantity or '—')}</div>
                </div>""",
                unsafe_allow_html=True,
            )
            if st.button("Inspect →", key=f"bm_go_{row['item_id']}", use_container_width=True):
                from metriguard.core.enums import ImageCategory
                from metriguard.pipeline import UploadedImage

                st.session_state["mg_pending_uploads"] = [UploadedImage(
                    filename=item.filename, data=item.image_path.read_bytes(),
                    category=ImageCategory.BACK if item.panel == "back" else ImageCategory.FRONT,
                )]
                st.session_state["mg_pending_scenario"] = ""
                st.session_state["mg_engine_key"] = view_key
                st.session_state.pop("mg_active_result", None)
                st.session_state["mg_dataset_truth"] = {
                    "title": item.title, "brand": item.brand, "net_quantity": item.net_quantity,
                }
                st.switch_page("metriguard/app_pages/inspection.py")

with st.expander("Full results table"):
    st.dataframe(
        view[[
            "product", "brand", "panel", "panel_type", "plausibility", "gate_tripped",
            "verdict", "declarations_found", "netq_truth", "netq_extracted", "netq_match",
            "brand_read", "ms",
        ]],
        hide_index=True, use_container_width=True,
        column_config={
            "plausibility": st.column_config.ProgressColumn(
                "Plausibility", min_value=0, max_value=1, format="%.2f"
            ),
        },
    )

st.caption(
    "Data: Open Food Facts (openfoodfacts.org), Open Database Licence. Photographs are "
    "crowd-sourced and may not reflect the current packaging of a product."
)
c.app_footer()
