"""New Inspection - the live analysis workflow.

Demonstrates the full chain in one page:

    upload → preprocess → OCR → declarations → classification → applicable
    rules → compliance checks → findings → evidence → inspector decision
"""

from __future__ import annotations

import time
from html import escape as _e

import streamlit as st

from metriguard.core.enums import (
    CheckResult, DeclarationField as DF, ImageCategory, ProductCategory,
)
from metriguard.demo.generator import cached_scenarios, scenario_calibration
from metriguard.interpretation.ecommerce import MATCH, MISMATCH, MISSING, REVIEW
from metriguard.pipeline import (
    Calibration, ImageValidationError, UploadedImage, run_inspection,
    persist_inspection, validate_upload,
)
from metriguard.ui import charts, components as c
from metriguard.ui.state import (
    current_user, get_ocr_engine, has_permission, llm_available,
    require_permission, set_active_inspection, set_active_result,
)
from metriguard.ui.theme import BRAND, MUTED, result_color
from metriguard.vision.annotate import draw_boxes, crop_evidence, polygon_to_original_bbox
from metriguard.vision.font_analysis import PackageShape
from metriguard.vision.readability import READABILITY_DISCLAIMER

SESSION_UPLOADS = "mg_pending_uploads"
SESSION_CALIBRATION = "mg_pending_calibration"
SESSION_SCENARIO = "mg_pending_scenario"


@st.cache_data(show_spinner=False, max_entries=512)
def _thumb(path: str) -> bytes:
    from metriguard.dataset.off_dataset import thumbnail
    from pathlib import Path as _P

    return thumbnail(_P(path))

user = current_user()

c.masthead(
    "New Inspection",
    "Upload packaged commodity images for live analysis, or load a built-in "
    "demonstration scenario.",
    chips=["Live OCR", "Deterministic rule engine", "Evidence-linked findings"],
)

if not require_permission("inspection.create"):
    c.app_footer()
    st.stop()

c.evidence_chain()


def _rgb(bgr):
    """Convert an OpenCV BGR array for display."""
    return bgr[:, :, ::-1]


# =========================================================================== #
# 1. Input
# =========================================================================== #
st.subheader("1 · Select images")

def stage(new: list[UploadedImage], *, replace: bool = False) -> int:
    """Add images to the pending set, de-duplicated by content hash."""
    import hashlib

    current: list[UploadedImage] = [] if replace else list(
        st.session_state.get(SESSION_UPLOADS, [])
    )
    seen = {hashlib.sha256(u.data).hexdigest() for u in current}

    added = 0
    for upload in new:
        digest = hashlib.sha256(upload.data).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        current.append(upload)
        added += 1

    st.session_state[SESSION_UPLOADS] = current
    st.session_state.pop("mg_dataset_truth", None)
    return added


tab_upload, tab_camera, tab_demo, tab_dataset = st.tabs(
    ["📤 Upload images", "📸 Take a photo", "🎬 Demonstration scenarios",
     "🗂️ Real products dataset"]
)

with tab_upload:
    st.caption(
        "Upload one or more photographs of the package. Assign each image to the "
        "face it shows — this drives placement checks under Rule 8(1). Add an "
        "e-commerce screenshot to enable cross-source comparison under Rule 6(10)."
    )
    files = st.file_uploader(
        "Package images",
        type=["jpg", "jpeg", "png", "webp", "bmp"],
        accept_multiple_files=True,
        help="Maximum 10 MB per image. Files are validated by content, not extension.",
    )

    if files:
        st.markdown("**Assign an image category to each file**")
        categories: dict[str, ImageCategory] = {}
        for i, f in enumerate(files):
            col_a, col_b = st.columns([2.4, 1.6])
            with col_a:
                st.markdown(
                    f"<div style='padding-top:8px;font-size:.86rem'>📎 {f.name} "
                    f"<span style='color:{MUTED}'>({f.size / 1024:.0f} KB)</span></div>",
                    unsafe_allow_html=True,
                )
            with col_b:
                default = ImageCategory.FRONT if i == 0 else ImageCategory.BACK
                choice = st.selectbox(
                    "Category",
                    options=list(ImageCategory),
                    index=list(ImageCategory).index(default),
                    format_func=lambda x: x.label,
                    key=f"cat_{i}_{f.name}",
                    label_visibility="collapsed",
                )
                categories[f.name] = choice

        if st.button("Add these images", type="primary", use_container_width=True):
            accepted, errors = [], []
            for f in files:
                upload = UploadedImage(
                    filename=f.name, data=f.getvalue(), category=categories[f.name]
                )
                try:
                    validate_upload(upload)
                    accepted.append(upload)
                except ImageValidationError as exc:
                    errors.append(str(exc))
            for err in errors:
                st.error(err, icon="⚠️")
            if accepted:
                added = stage(accepted)
                st.session_state[SESSION_SCENARIO] = ""
                st.success(
                    f"{added} image(s) added to this inspection."
                    + (" Duplicates were skipped." if added < len(accepted) else ""),
                    icon="✅",
                )
                st.rerun()

with tab_camera:
    st.caption(
        "Photograph the package directly with your device camera. You can capture "
        "several faces one after another — each capture is added to the same "
        "inspection."
    )
    st.markdown(
        """
**How to get a good capture**

1. Lay the package on a flat, plain surface in even light — avoid direct flash,
   which blows out glossy laminate and destroys the printed contrast.
2. Hold the camera **square to the label**, not at an angle. The system corrects
   skew up to about 20°, but a square shot reads far more reliably.
3. Fill the frame with the panel you are capturing. Small text in a small part of
   a large photo is the single most common cause of a missed declaration.
4. Capture the **Front** panel first, then the **Back** or **Side** carrying the
   statutory declaration block, then an **MRP close-up** if the price is small.
5. Check the readability indicator after analysis — if it is below 60, re-shoot
   rather than trusting the result.
        """
    )

    camera_col, meta_col = st.columns([1.3, 1], gap="large")

    with meta_col:
        capture_category = st.selectbox(
            "What does this photo show?",
            options=list(ImageCategory),
            index=list(ImageCategory).index(ImageCategory.FRONT),
            format_func=lambda x: x.label,
            key="capture_category",
            help=(
                "Front / MRP close-up images are treated as the principal display "
                "panel for the placement check under Rule 8(1)."
            ),
        )
        st.info(
            "Your browser will ask for camera permission. Camera capture requires a "
            "secure context — it works on the deployed HTTPS app and on localhost, "
            "but not over plain HTTP on a remote host.",
            icon="🔐",
        )

    with camera_col:
        shot = st.camera_input(
            "Take a photograph of the package", key="camera_shot"
        )

    if shot is not None:
        from datetime import datetime

        stamp = datetime.now().strftime("%H%M%S")
        upload = UploadedImage(
            filename=f"capture_{capture_category.value.lower()}_{stamp}.jpg",
            data=shot.getvalue(),
            category=capture_category,
        )
        try:
            validate_upload(upload)
        except ImageValidationError as exc:
            st.error(str(exc), icon="⚠️")
        else:
            st.success(
                f"Captured {len(upload.data) / 1024:.0f} KB. Add it to the inspection "
                "below, then take another photo for the next face if needed.",
                icon="📸",
            )
            if st.button(
                f"➕ Add this photo as “{capture_category.label}”",
                type="primary", use_container_width=True,
            ):
                added = stage([upload])
                st.session_state[SESSION_SCENARIO] = ""
                if added:
                    st.success("Photo added to this inspection.", icon="✅")
                else:
                    st.info("That photo has already been added.", icon="ℹ️")
                st.rerun()

with tab_demo:
    st.caption(
        "Five scenarios exercise different parts of the rule engine. Images are "
        "generated synthetically at runtime and analysed by the same live "
        "pipeline as a real upload — nothing is pre-computed."
    )
    scenarios = cached_scenarios()
    for scenario in scenarios:
        with st.container(border=True):
            head, action = st.columns([3.4, 1])
            with head:
                st.markdown(f"**{scenario.title}**")
                st.caption(scenario.description)
                st.markdown(
                    f"<span class='mg-chip'>Expected: {scenario.expected}</span>"
                    + (
                        "<span class='mg-chip'>Includes physical calibration</span>"
                        if scenario.calibration else ""
                    ),
                    unsafe_allow_html=True,
                )
            with action:
                if st.button("Load", key=f"load_{scenario.key}", use_container_width=True):
                    stage(
                        [
                            UploadedImage(filename=name, data=data, category=category)
                            for name, category, data in scenario.images
                        ],
                        replace=True,
                    )
                    st.session_state[SESSION_CALIBRATION] = scenario_calibration(scenario)
                    st.session_state[SESSION_SCENARIO] = scenario.key
                    st.rerun()

            thumbs = st.columns(max(3, len(scenario.images)))
            for col, (name, category, data) in zip(thumbs, scenario.images):
                col.image(data, caption=f"{category.label} · {name}", use_container_width=True)

with tab_dataset:
    from metriguard.dataset.off_dataset import load_dataset

    dataset_items = load_dataset()
    if not dataset_items:
        st.info(
            "No real-product dataset found. Run `python import_json_front.py` and "
            "`python import_json_back.py` from the project root to download real "
            "Indian packaged-commodity photographs from Open Food Facts.",
            icon="🗂️",
        )
    else:
        st.caption(
            f"{len(dataset_items)} real photographs of Indian packaged products "
            "(Open Food Facts, crowd-sourced, ODbL). Pick one to run it through the "
            "same live pipeline. Each record carries ground truth for brand and net "
            "quantity, so you can check what the system read against it."
        )
        f_col, p_col = st.columns([2.2, 1])
        query = f_col.text_input(
            "Search products", placeholder="e.g. Parle, Britannia, biscuit, 200 g",
            key="ds_query",
        )
        panel_filter = p_col.selectbox(
            "Panel", ["All", "Back of pack", "Front / packaging"], key="ds_panel"
        )
        pool = [
            it for it in dataset_items
            if (not query or query.lower() in f"{it.title} {it.net_quantity}".lower())
            and (
                panel_filter == "All"
                or (panel_filter == "Back of pack") == (it.panel == "back")
            )
        ]
        st.caption(f"{len(pool)} matching photograph(s) · showing the first 12")
        for row_start in range(0, min(12, len(pool)), 4):
            cols = st.columns(4)
            for col, it in zip(cols, pool[row_start:row_start + 4]):
                with col:
                    st.image(_thumb(str(it.image_path)), use_container_width=True)
                    st.markdown(
                        f"<div class='mg-gcard'><div class='mg-gtitle'>{_e(it.title)}</div>"
                        f"<div class='mg-gmeta'>{'Back of pack' if it.panel == 'back' else 'Front'}"
                        f" · truth: {_e(it.net_quantity or '—')}</div></div>",
                        unsafe_allow_html=True,
                    )
                    if st.button("Load", key=f"ds_load_{it.item_id}", use_container_width=True):
                        stage(
                            [UploadedImage(
                                filename=it.filename,
                                data=it.image_path.read_bytes(),
                                category=(
                                    ImageCategory.BACK if it.panel == "back"
                                    else ImageCategory.FRONT
                                ),
                            )],
                            replace=True,
                        )
                        st.session_state[SESSION_SCENARIO] = ""
                        st.session_state["mg_dataset_truth"] = {
                            "title": it.title, "brand": it.brand,
                            "net_quantity": it.net_quantity,
                        }
                        st.rerun()

uploads: list[UploadedImage] = st.session_state.get(SESSION_UPLOADS, [])

if not uploads:
    st.info(
        "Upload images, take a photo, or load a demonstration scenario to begin.",
        icon="ℹ️",
    )
    c.app_footer()
    st.stop()

# --------------------------------------------------------------------------- #
# Staged images
# --------------------------------------------------------------------------- #
st.markdown(f"##### Images staged for this inspection ({len(uploads)})")

preview_cols = st.columns(4)
for i, upload in enumerate(uploads):
    with preview_cols[i % len(preview_cols)]:
        st.image(upload.data, use_container_width=True)
        st.markdown(
            f"<div style='font-size:.76rem;font-weight:650'>{upload.category.label}</div>"
            f"<div style='font-size:.72rem;color:{MUTED};word-break:break-all'>"
            f"{upload.filename}</div>",
            unsafe_allow_html=True,
        )
        if st.button("Remove", key=f"rm_{i}_{upload.image_key}", use_container_width=True):
            remaining = [u for j, u in enumerate(uploads) if j != i]
            st.session_state[SESSION_UPLOADS] = remaining
            st.rerun()

if not any(u.category is ImageCategory.FRONT for u in uploads):
    st.warning(
        "No image is marked as the **Front** panel. Placement checks under Rule 8(1) "
        "need a front-panel photograph, and without one that check is referred for "
        "field verification.",
        icon="⚠️",
    )

# =========================================================================== #
# 2. Options
# =========================================================================== #
st.divider()
st.subheader("2 · Analysis options")

opt_left, opt_right = st.columns([1, 1], gap="large")

with opt_left:
    st.markdown("**Inspection particulars**")
    location = st.text_input(
        "Location / premises", placeholder="e.g. Metro Retail, Koramangala, Bengaluru"
    )
    remarks = st.text_area(
        "Inspector's remarks", placeholder="Optional notes for the report", height=90
    )

    use_llm = False
    if llm_available():
        use_llm = st.toggle(
            "Use optional LLM extraction assist",
            value=False,
            help=(
                "The language model may only propose values for declarations the "
                "deterministic extractor could not find, and each proposal must "
                "appear verbatim in the OCR text. It never decides compliance."
            ),
        )
    else:
        st.caption(
            "🔌 LLM assist is not configured. All extraction runs on the "
            "deterministic regex/NLP engine — the system is fully functional without it."
        )

    from metriguard.core.config import get_settings as _gs
    from metriguard.perception.ocr_engine import available_engines

    engines = available_engines()
    engine_keys = list(engines)
    default_key = _gs().ocr_engine if _gs().ocr_engine in engines else "custom"
    engine_key = st.radio(
        "OCR engine",
        engine_keys,
        index=engine_keys.index(st.session_state.get("mg_engine_key", default_key))
        if st.session_state.get("mg_engine_key", default_key) in engine_keys else 0,
        format_func=lambda k: {
            "custom": "🧠 Custom MLP (trained from scratch, offline)",
            "rapidocr": "🛰️ RapidOCR PP-OCR (pretrained, best on real photos)",
        }.get(k, engines[k]),
        horizontal=False,
        help=(
            "The custom engine is the project's own model, trained on synthetic glyphs. "
            "It is excellent on clean, flat labels. The optional pretrained engine is far "
            "more robust on real phone photographs. Either way, the reliability gate "
            "stops unreadable OCR from producing accusations."
        ),
    )
    st.session_state["mg_engine_key"] = engine_key
    if len(engines) == 1:
        st.caption(
            "Install `requirements-extras.txt` to enable the optional RapidOCR engine "
            "for real-world photographs."
        )

with opt_right:
    st.markdown("**Physical calibration (Rule 7 font size)**")
    st.caption(
        "A photograph carries no physical scale, so character height in millimetres "
        "cannot be determined from an image alone. Supply the real package "
        "dimensions to enable an estimated millimetre measurement; otherwise the "
        "font-size check returns “field verification required”."
    )

    stored: Calibration = st.session_state.get(SESSION_CALIBRATION, Calibration())
    enable_cal = st.toggle("Provide package dimensions", value=stored.enabled)

    calibration = Calibration()
    if enable_cal:
        shape = st.selectbox(
            "Package shape",
            options=list(PackageShape),
            index=list(PackageShape).index(stored.shape),
            format_func=lambda s: s.value.title(),
            help="Rule 7(4) computes the principal display panel area by shape.",
        )
        col1, col2 = st.columns(2)
        width_mm = col1.number_input(
            "Photographed face width (mm)", min_value=0.0, max_value=2000.0,
            value=float(stored.package_width_mm or 100.0), step=5.0,
            help="The real width of the package face that fills the image.",
        )
        moulded = col2.checkbox(
            "Declarations blown / formed / moulded", value=stored.is_moulded,
            help="Rule 7 Table-I sets higher minimum heights for moulded declarations.",
        )

        if shape is PackageShape.RECTANGULAR:
            col1, col2 = st.columns(2)
            w_cm = col1.number_input("Panel width (cm)", 0.0, 200.0, float(stored.width_cm or 10.0), 0.5)
            h_cm = col2.number_input("Panel height (cm)", 0.0, 200.0, float(stored.height_cm or 15.0), 0.5)
            calibration = Calibration(
                enabled=True, package_width_mm=width_mm, shape=shape,
                width_cm=w_cm, height_cm=h_cm, is_moulded=moulded,
            )
        elif shape is PackageShape.CYLINDRICAL:
            col1, col2 = st.columns(2)
            d_cm = col1.number_input("Diameter (cm)", 0.0, 200.0, float(stored.diameter_cm or 7.0), 0.5)
            h_cm = col2.number_input("Height (cm)", 0.0, 200.0, float(stored.height_cm or 12.0), 0.5)
            calibration = Calibration(
                enabled=True, package_width_mm=width_mm, shape=shape,
                diameter_cm=d_cm, height_cm=h_cm, is_moulded=moulded,
            )
        else:
            surface = st.number_input(
                "Total surface area (cm²)", 0.0, 100000.0,
                float(stored.total_surface_sqcm or 300.0), 10.0,
            )
            calibration = Calibration(
                enabled=True, package_width_mm=width_mm, shape=shape,
                total_surface_sqcm=surface, is_moulded=moulded,
            )

        from metriguard.vision.font_analysis import pdp_area_sqcm, required_height_mm

        area = pdp_area_sqcm(
            calibration.shape, height_cm=calibration.height_cm,
            width_cm=calibration.width_cm, diameter_cm=calibration.diameter_cm,
            total_surface_sqcm=calibration.total_surface_sqcm,
        )
        if area > 0:
            req = required_height_mm(area, moulded=calibration.is_moulded)
            st.markdown(
                f'<div class="mg-note">Principal display panel area '
                f"<b>{area:.0f} cm²</b> ({req.band_label}) → Rule 7 Table-I requires a "
                f"minimum character height of <b>{req.min_height_mm:.1f} mm</b>.</div>",
                unsafe_allow_html=True,
            )

st.session_state[SESSION_CALIBRATION] = calibration

# =========================================================================== #
# 3. Run
# =========================================================================== #
st.divider()
st.subheader("3 · Run analysis")

st.markdown(
    " ".join(
        f"<span class='mg-chip'>{u.category.label}: {u.filename}</span>" for u in uploads
    ),
    unsafe_allow_html=True,
)

run_col, clear_col = st.columns([3, 1])
run_clicked = run_col.button(
    f"▶ Analyse {len(uploads)} image(s)", type="primary", use_container_width=True
)
if clear_col.button("Clear", use_container_width=True):
    for key in (SESSION_UPLOADS, SESSION_CALIBRATION, SESSION_SCENARIO):
        st.session_state.pop(key, None)
    st.rerun()

# Always created so the element tree stays stable across reruns; otherwise the
# results tabs below would reset to the first tab on the next interaction.
stepper = st.empty()
if not run_clicked and st.session_state.get("mg_stepper_detail") and st.session_state.get(
    "mg_active_result"
):
    stepper.markdown(
        c.pipeline_stepper(done_through=5, detail=st.session_state["mg_stepper_detail"]),
        unsafe_allow_html=True,
    )

if run_clicked:
    stepper.markdown(c.pipeline_stepper(active=0), unsafe_allow_html=True)
    try:
        engine = get_ocr_engine(engine_key)
    except Exception as exc:
        st.error(f"The OCR engine could not be started: {exc}", icon="🚫")
        st.stop()

    started = time.perf_counter()
    outcome = run_inspection(
        uploads,
        ocr_engine=engine,
        calibration=calibration,
        use_llm=use_llm,
        demo_scenario=st.session_state.get(SESSION_SCENARIO, ""),
    )
    elapsed = time.perf_counter() - started
    regions = sum(len(p.ocr.boxes) for p in outcome.pages)
    applicable = len(outcome.engine_result.applicable)
    detail = {
        0: f"{regions} text regions",
        1: f"{len(outcome.ocr_corrections)} repairs",
        2: f"{len(outcome.extraction.fields)} declarations",
        3: f"{applicable} rules apply",
        4: f"{len(outcome.engine_result.findings)} findings",
        5: f"{elapsed:.2f}s · reliability {outcome.reliability:.0%}",
    }
    for i in range(6):
        stepper.markdown(
            c.pipeline_stepper(active=i + 1, done_through=i, detail=detail),
            unsafe_allow_html=True,
        )
        time.sleep(0.12)
    st.session_state["mg_stepper_detail"] = detail

    outcome.reference = ""
    set_active_result(outcome)
    st.session_state.pop("mg_saved_reference", None)
    st.session_state["mg_pending_location"] = location
    st.session_state["mg_pending_remarks"] = remarks

outcome = st.session_state.get("mg_active_result")
if outcome is None:
    c.app_footer()
    st.stop()

# =========================================================================== #
# 4. Results
# =========================================================================== #
st.divider()

for warning in outcome.warnings:
    st.warning(warning, icon="⚠️")

if not outcome.pages:
    st.error("No images could be analysed.", icon="🚫")
    c.app_footer()
    st.stop()

engine_result = outcome.engine_result
findings = engine_result.findings
counts = {
    "pass": sum(1 for e in engine_result.evaluations if e.result is CheckResult.PASS),
    "fail": len(engine_result.failures),
    "review": len(engine_result.reviews),
    "na": sum(
        1 for e in engine_result.evaluations if e.result is CheckResult.NOT_APPLICABLE
    ),
}

c.verdict_banner(
    outcome.verdict,
    outcome.score.overall,
    f"{counts['pass']} checks passed · {counts['fail']} failed · "
    f"{counts['review']} require review · analysed in {outcome.processing_ms} ms",
)

st.write("")
c.metric_row([
    ("Checks passed", counts["pass"], "Applicable rules satisfied", result_color("PASS"), "✅"),
    ("Checks failed", counts["fail"], "Deterministic rule failures", result_color("FAIL"), "⛔"),
    ("Require review", counts["review"], "Referred to the inspector",
     result_color("REQUIRES_HUMAN_REVIEW"), "⚖️"),
    ("Not applicable", counts["na"], "Excluded by the applicability engine",
     result_color("NOT_APPLICABLE"), "➖"),
    ("OCR reliability", f"{outcome.reliability:.0%}",
     "Plausible label text (reliability gate input)",
     "#1F7A4D" if outcome.reliability >= 0.75
     else "#B88400" if outcome.reliability >= 0.45 else "#B3261E", "🛡️"),
])

from metriguard.dataset.off_dataset import classify_panel

panel_types = [
    f"{p.upload.category.label}: {classify_panel(p.ocr.full_text, p.ocr.plausibility)}"
    for p in outcome.pages
]
strip = st.columns([1.2, 1, 1.3])
with strip[0]:
    c.insight(
        "OCR engine",
        f"<b>{outcome.ocr_engine or '—'}</b><br>"
        f"<span style='color:#5B6472'>{sum(len(p.ocr.boxes) for p in outcome.pages)} text "
        f"regions · {outcome.processing_ms} ms</span>",
    )
with strip[1]:
    c.insight(
        "Domain OCR repair",
        f"<b>{len(outcome.ocr_corrections)} correction(s)</b><br>"
        f"<span style='color:#5B6472'>Legal-Metrology lexicon, raw text kept for audit</span>",
    )
with strip[2]:
    c.insight(
        "Panel coverage",
        "<br>".join(panel_types)
        + "<br><span style='color:#5B6472'>Absent declarations only count if the "
          "panel carrying them was photographed.</span>",
    )

if outcome.reliability_gate_tripped:
    st.error(
        f"**Reliability gate engaged.** Only {outcome.reliability:.0%} of the recognised "
        "text reads as plausible label wording, so this photograph cannot support a finding "
        "of non-compliance. Every failure has been referred for human review and the verdict "
        "is *Inconclusive*. Re-photograph the declaration panel square-on, in even light, "
        "filling the frame"
        + (", or switch to the RapidOCR engine for real-world photographs." if
           engine_key == "custom" and "rapidocr" in engines else "."),
        icon="🛡️",
    )

from metriguard.dataset.off_dataset import PANEL_DECLARATION

absence_fails = [
    e for e in outcome.engine_result.failures
    if (e.outcome.detected or "").lower().startswith("not found")
]
if absence_fails and not outcome.reliability_gate_tripped and not any(
    PANEL_DECLARATION in pt for pt in panel_types
):
    st.warning(
        f"**Coverage check.** {len(absence_fails)} finding(s) are based on a declaration "
        "being *absent*, but none of the supplied photographs looks like the panel that "
        "normally carries the statutory declarations (MRP, net quantity, manufacturer, "
        "dates). Absence findings assume the whole package was photographed. Add the back "
        "or side panel before relying on them.",
        icon="🧭",
    )

truth = st.session_state.get("mg_dataset_truth")
if truth:
    from metriguard.dataset.off_dataset import brand_found, quantity_matches

    netq = outcome.extraction.value_of(DF.NET_QUANTITY)
    q_ok = quantity_matches(netq, truth["net_quantity"])
    b_ok = brand_found("\n".join(p.ocr.full_text for p in outcome.pages), truth["brand"])

    def _tick(v):
        return "✅" if v else ("—" if v is None else "❌")

    st.markdown(
        f"""<div class="mg-card mg-card--accent" style="margin-top:10px">
        <b>Ground truth check · {_e(truth['title'])}</b>
        <div style="font-size:.82rem;color:#5B6472;margin-top:4px;line-height:1.8">
        {_tick(b_ok)} Brand <b>{_e(truth['brand'] or '—')}</b> read on the photo &nbsp;·&nbsp;
        {_tick(q_ok)} Net quantity truth <b>{_e(truth['net_quantity'] or '—')}</b>
        vs extracted <b>{_e(netq or 'not found')}</b>
        </div></div>""",
        unsafe_allow_html=True,
    )

tabs = st.tabs([
    "📊 Summary",
    "🏷️ Declarations",
    "🔬 OCR Evidence",
    "📜 Rules Applied",
    "🚨 Findings & Evidence Chain",
    "🛠️ Fix-it Simulator",
    "🛒 Cross-source",
])

# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #
with tabs[0]:
    left, right = st.columns([1.25, 1], gap="large")

    with left:
        st.plotly_chart(
            charts.score_components(outcome.score.as_dict()), use_container_width=True
        )
        st.markdown("**How this score was computed**")
        for line in outcome.score.rationale:
            st.markdown(f"- {line}")

    with right:
        st.plotly_chart(
            charts.readability_gauge(outcome.readability.score), use_container_width=True
        )
        st.caption(READABILITY_DISCLAIMER)

    st.divider()
    left, right = st.columns(2, gap="large")

    with left:
        st.markdown("**Product classification**")
        cls = outcome.classification
        st.markdown(
            f"""<div class="mg-card">
            <div style="font-size:1.05rem;font-weight:700;color:{BRAND}">
                {cls.category.label}</div>
            <div style="font-size:.8rem;color:{MUTED};margin-top:2px">
                Confidence {cls.confidence:.0%} ·
                {'Imported commodity' if cls.is_imported else 'Domestic commodity'}</div>
            </div>""",
            unsafe_allow_html=True,
        )
        if cls.requires_review:
            st.warning(
                "The product category could not be determined confidently. Rules that "
                "depend on category were referred for human review rather than guessed.",
                icon="⚠️",
            )
        if cls.matched_terms:
            st.caption("Classification evidence: " + ", ".join(cls.matched_terms[:10]))
        if cls.import_evidence:
            st.caption("Import indicators: " + "; ".join(cls.import_evidence[:3]))

    with right:
        st.markdown("**Image quality**")
        for page in outcome.pages:
            q = page.quality
            st.markdown(
                f"""<div class="mg-card" style="margin-bottom:7px;padding:11px 14px">
                <div style="display:flex;justify-content:space-between">
                    <b style="font-size:.85rem">{page.upload.category.label}</b>
                    <span style="font-size:.85rem;font-weight:700">{q.quality_score:.0f}/100
                        <span style="color:{MUTED};font-weight:500">({q.verdict})</span></span>
                </div>
                <div style="font-size:.75rem;color:{MUTED};margin-top:3px">
                    Sharpness {q.blur_score:.0f} · Contrast {q.contrast_score:.0f} ·
                    Brightness {q.brightness_score:.0f} · Skew {q.skew_deg:+.1f}°
                </div></div>""",
                unsafe_allow_html=True,
            )
            for issue in q.issues:
                st.caption(f"• {issue}")

    if outcome.ocr_corrections:
        st.divider()
        st.markdown("**Domain OCR repair**")
        st.caption(
            "OCR slips repaired against the closed vocabulary of Legal Metrology "
            "declarations before any rule ran. Brand names, addresses and numbers are "
            "never rewritten; the raw reading is preserved for audit."
        )
        st.markdown(
            " ".join(
                f"<span class='mg-diff-old'>{_e(old)}</span> → "
                f"<span class='mg-diff-new'>{_e(new)}</span>&nbsp;&nbsp;"
                for old, new in outcome.ocr_corrections[:24]
            ),
            unsafe_allow_html=True,
        )

    if outcome.llm.used:
        st.divider()
        st.markdown("**Optional LLM extraction assist**")
        if outcome.llm.filled_fields:
            st.info(
                f"{outcome.llm.model} proposed values for "
                f"{len(outcome.llm.filled_fields)} declaration(s) the deterministic "
                f"extractor did not find: "
                f"{', '.join(f.replace('_', ' ').title() for f in outcome.llm.filled_fields)}. "
                f"Each was verified to appear verbatim in the OCR text and is marked "
                f"'LLM Assist' below. The model played no part in any compliance decision.",
                icon="🤖",
            )
        else:
            st.caption(
                f"{outcome.llm.model} ran in {outcome.llm.elapsed_ms} ms and proposed no "
                "additional values — the deterministic extractor had already found "
                "everything it could ground in the OCR text."
            )

# --------------------------------------------------------------------------- #
# Declarations
# --------------------------------------------------------------------------- #
with tabs[1]:
    st.markdown("#### Mandatory declaration checklist")
    st.caption(
        "Each declaration is shown with the value detected, the confidence of the "
        "extraction and the rule outcome that assessed it."
    )

    check_by_field: dict[str, CheckResult] = {}
    for ev in engine_result.evaluations:
        if ev.outcome.field:
            existing = check_by_field.get(ev.outcome.field.value)
            # Keep the worst outcome per field.
            rank = {
                CheckResult.FAIL: 0, CheckResult.REQUIRES_HUMAN_REVIEW: 1,
                CheckResult.WARNING: 2, CheckResult.PASS: 3,
                CheckResult.NOT_APPLICABLE: 4,
            }
            if existing is None or rank[ev.result] < rank[existing]:
                check_by_field[ev.outcome.field.value] = ev.result

    CORE_FIELDS = [
        DF.MANUFACTURER_NAME, DF.MANUFACTURER_ADDRESS, DF.PACKER_NAME,
        DF.IMPORTER_NAME, DF.IMPORTER_ADDRESS, DF.COUNTRY_OF_ORIGIN,
        DF.GENERIC_NAME, DF.BRAND_NAME, DF.NET_QUANTITY,
        DF.RETAIL_SALE_PRICE, DF.UNIT_SALE_PRICE,
        DF.MANUFACTURE_DATE, DF.PACKING_DATE, DF.BEST_BEFORE, DF.CONSUMER_CARE,
    ]

    left, right = st.columns([1.15, 1], gap="large")

    with left:
        for f in CORE_FIELDS:
            cand = outcome.extraction.get(f)
            result = check_by_field.get(
                f.value,
                CheckResult.PASS if cand else CheckResult.NOT_APPLICABLE,
            )
            detail = ""
            if cand:
                detail = f"{cand.confidence:.0%} confidence · {cand.source.value.replace('_', ' ').title()}"
                if cand.ref:
                    detail += f" · {cand.ref.image_key}"
            c.declaration_row(f.label, cand.value if cand else "", result, detail)

    with right:
        import pandas as pd

        rows = [
            {"field": f.label, "confidence": cand.confidence}
            for f, cand in outcome.extraction.fields.items()
        ]
        if rows:
            st.plotly_chart(
                charts.confidence_scatter(pd.DataFrame(rows)), use_container_width=True
            )

        if outcome.extraction.notes:
            st.markdown("**Extraction notes**")
            for n in outcome.extraction.notes:
                st.caption(f"• {n}")

        if outcome.extraction.price_candidates:
            st.markdown("**All price values detected**")
            for cand in outcome.extraction.price_candidates:
                st.markdown(
                    f"<span class='mg-chip'>{cand.value} "
                    f"({cand.confidence:.0%})</span>",
                    unsafe_allow_html=True,
                )

# --------------------------------------------------------------------------- #
# OCR evidence viewer
# --------------------------------------------------------------------------- #
with tabs[2]:
    st.markdown("#### Visual OCR evidence")
    st.caption(
        "Select a recognised text element to highlight exactly where on the package "
        "it was read from. This is the link between pixels and declarations."
    )

    page_keys = [p.key for p in outcome.pages]
    selected_key = st.selectbox(
        "Image",
        page_keys,
        format_func=lambda k: next(
            (f"{p.upload.category.label} — {p.upload.filename}"
             for p in outcome.pages if p.key == k), k
        ),
    )
    page = outcome.page(selected_key)

    if page is None or not page.ocr.boxes:
        st.warning(
            "No text was recognised in this image. "
            + "; ".join(page.quality.issues if page else []),
            icon="⚠️",
        )
    else:
        options = list(range(len(page.ocr.boxes)))
        chosen = st.selectbox(
            "Recognised text element",
            options,
            format_func=lambda i: (
                f"#{i:02d}  ({page.ocr.boxes[i].confidence:.0%})  "
                f"{page.ocr.boxes[i].text[:70]}"
            ),
        )
        box = page.ocr.boxes[chosen]

        view_left, view_right = st.columns([1.5, 1], gap="large")

        with view_left:
            annotated = draw_boxes(page.processed, page.ocr.boxes, highlight_index=chosen)
            st.image(
                _rgb(annotated),
                caption=(
                    f"{len(page.ocr.boxes)} text regions detected · "
                    f"element #{chosen} highlighted"
                ),
                use_container_width=True,
            )

        with view_right:
            original_bbox = polygon_to_original_bbox(box.polygon, page.transform)
            st.image(
                _rgb(crop_evidence(page.original, original_bbox)),
                caption="Evidence crop from the original photograph",
                use_container_width=True,
            )
            raw_html = (
                f"<div style='font-size:.76rem;margin:-4px 0 8px 0'>Raw OCR: "
                f"<span class='mg-diff-old'>{_e(box.raw_text)}</span> → repaired by the "
                f"domain lexicon</div>"
                if box.was_corrected else ""
            )
            st.markdown(
                f"""<div class="mg-card">
                <div style="font-size:.72rem;text-transform:uppercase;letter-spacing:.06em;
                            color:{MUTED};font-weight:650">Recognised text</div>
                <div style="font-size:1rem;font-weight:650;margin:4px 0 9px 0">
                    {_e(box.text)}</div>{raw_html}
                <div style="font-size:.78rem;color:{MUTED};line-height:1.7">
                    Bounding box (original): {original_bbox}<br>
                    Character height: {box.char_height_px:.1f} px<br>
                    Mean glyph width: {box.avg_char_width_px:.1f} px<br>
                    Engine: {page.ocr.engine}
                </div></div>""",
                unsafe_allow_html=True,
            )
            c.confidence_bar(box.confidence, "OCR confidence")

            linked = [
                f.label for f, cand in outcome.extraction.fields.items()
                if cand.ref and cand.ref.image_key == page.key
                and cand.ref.ocr_index == box.line_index
            ]
            if linked:
                st.success(
                    "This text element produced the declaration(s): "
                    + ", ".join(linked),
                    icon="🔗",
                )

        with st.expander("Preprocessing steps applied to this image"):
            for step in page.steps:
                st.markdown(f"- {step}")
            st.caption(
                "The original photograph is never modified. OCR runs on the processed "
                "image, and every bounding box is mapped back to original coordinates "
                "so evidence always shows the real package."
            )
            orig_col, proc_col = st.columns(2)
            orig_col.image(_rgb(page.original), caption="Original", use_container_width=True)
            proc_col.image(_rgb(page.processed), caption="Processed", use_container_width=True)

        with st.expander("Full extracted text"):
            st.code(page.ocr.full_text or "(no text)", language=None)

# --------------------------------------------------------------------------- #
# Rules applied
# --------------------------------------------------------------------------- #
with tabs[3]:
    st.markdown("#### Applicable rules and outcomes")
    st.caption(
        "The applicability engine decides which rules apply before any validation "
        "runs, so declarations that do not apply to this product never generate a "
        "finding."
    )

    show_na = st.checkbox("Show rules that do not apply", value=False)

    for ev in engine_result.evaluations:
        if not show_na and ev.result is CheckResult.NOT_APPLICABLE:
            continue
        with st.container(border=True):
            head, badge_col = st.columns([3.3, 1])
            with head:
                st.markdown(f"**{ev.rule_id} · {ev.title}**")
                c.rule_reference(ev.rule_id, ev.legal_reference)
            with badge_col:
                st.markdown(
                    c.result_badge(ev.result.value) + " " + c.severity_badge(ev.severity.value)
                    if ev.result in (CheckResult.FAIL, CheckResult.REQUIRES_HUMAN_REVIEW)
                    else c.result_badge(ev.result.value),
                    unsafe_allow_html=True,
                )

            st.markdown(
                f"<div style='font-size:.82rem;color:{MUTED}'>"
                f"<b>Applicability:</b> {ev.applicability.value.replace('_', ' ').title()} — "
                f"{ev.applicability_reason}</div>",
                unsafe_allow_html=True,
            )
            if ev.result is not CheckResult.NOT_APPLICABLE:
                st.markdown(
                    f"<div style='font-size:.82rem;margin-top:5px'>"
                    f"<b>Requirement:</b> {ev.outcome.expected or ev.rule.get('requirement', '')}<br>"
                    f"<b>Detected:</b> {ev.outcome.detected or '—'}<br>"
                    f"<b>Assessment:</b> {ev.outcome.reason}</div>",
                    unsafe_allow_html=True,
                )

# --------------------------------------------------------------------------- #
# Findings + evidence chain
# --------------------------------------------------------------------------- #
with tabs[4]:
    st.markdown("#### Findings and the compliance evidence chain")

    if not findings:
        st.success(
            "No findings were raised. Every applicable check passed.", icon="✅"
        )
    else:
        st.caption(
            f"{len(findings)} finding(s). Failures are deterministic rule breaches; "
            "review items are questions the system will not answer on its own."
        )
        c.severity_legend()
        st.write("")

        for index, ev in enumerate(findings, start=1):
            with st.container(border=True):
                head, badge_col = st.columns([3, 1.2])
                with head:
                    st.markdown(f"##### {index}. {ev.title}")
                    c.rule_reference(ev.rule_id, ev.legal_reference)
                with badge_col:
                    st.markdown(
                        c.severity_badge(ev.severity.value) + " "
                        + c.result_badge(ev.result.value),
                        unsafe_allow_html=True,
                    )

                c.evidence_chain(active="Finding")

                detail_col, evidence_col = st.columns([1.35, 1], gap="large")

                with detail_col:
                    st.markdown(
                        f"""<div style="font-size:.85rem;line-height:1.75">
                        <b>Declaration:</b> {ev.outcome.field.label if ev.outcome.field else '—'}<br>
                        <b>Requirement:</b> {ev.outcome.expected}<br>
                        <b>Detected:</b> {ev.outcome.detected or '—'}<br>
                        <b>Basis of finding:</b> {ev.outcome.reason}<br>
                        <b>Recommended action:</b> {ev.rule.get('recommended_action', '—')}
                        </div>""",
                        unsafe_allow_html=True,
                    )
                    st.write("")
                    c.confidence_bar(ev.outcome.confidence, "Automated confidence")

                    if ev.result is CheckResult.REQUIRES_HUMAN_REVIEW:
                        st.info(
                            "This is flagged for human review rather than asserted as a "
                            "violation. The system will not declare non-compliance where "
                            "automated determination is unreliable.",
                            icon="⚖️",
                        )

                with evidence_col:
                    shown = False
                    for ref in ev.outcome.evidence[:2]:
                        page = outcome.page(ref.image_key)
                        if page is None:
                            continue
                        box = next(
                            (b for b in page.ocr.boxes if b.line_index == ref.ocr_index),
                            None,
                        )
                        if box is None:
                            continue
                        bbox = polygon_to_original_bbox(box.polygon, page.transform)
                        st.image(
                            _rgb(crop_evidence(page.original, bbox)),
                            caption=ref.caption or "Evidence region",
                            use_container_width=True,
                        )
                        if ref.snippet:
                            st.caption(f"OCR text: “{ref.snippet[:160]}”")
                        shown = True
                    if not shown:
                        front = next(
                            (p for p in outcome.pages
                             if p.upload.category is ImageCategory.FRONT),
                            outcome.pages[0],
                        )
                        st.image(
                            _rgb(front.original),
                            caption=(
                                "The declaration was not located on the images supplied. "
                                "Panel examined in full."
                            ),
                            use_container_width=True,
                        )

                if ev.outcome.details:
                    with st.expander("Technical detail"):
                        st.json(ev.outcome.details)

# --------------------------------------------------------------------------- #
# Fix-it simulator
# --------------------------------------------------------------------------- #
with tabs[5]:
    from metriguard.compliance.remediation import (
        draft_declaration_block, render_draft_png, score_gains, simulate, suggest_fix,
    )

    c.section_header(
        "What would it take to pass?",
        "Tick the findings the manufacturer fixes. The score is recomputed with the same "
        "published methodology, and corrective wording is drafted for each item. This is "
        "advisory only: recorded findings are never changed.",
        kicker="Fix-it simulator",
    )

    if not findings:
        st.success("Nothing to fix. Every applicable check passed.", icon="🎉")
    else:
        gains = dict(score_gains(outcome))
        sim_left, sim_right = st.columns([1.35, 1], gap="large")
        with sim_left:
            b1, b2 = st.columns(2)
            if b1.button("Select all", use_container_width=True, key="fix_all"):
                for ev in findings:
                    st.session_state[f"fix_{ev.rule_id}"] = True
            if b2.button("Clear", use_container_width=True, key="fix_none"):
                for ev in findings:
                    st.session_state[f"fix_{ev.rule_id}"] = False

            fixed: set[str] = set()
            for ev in findings:
                with st.container(border=True):
                    top = st.columns([3.2, 1])
                    with top[0]:
                        if st.checkbox(
                            f"**{ev.rule_id}** · {ev.title}", key=f"fix_{ev.rule_id}"
                        ):
                            fixed.add(ev.rule_id)
                    with top[1]:
                        st.markdown(
                            c.severity_badge(ev.severity.value)
                            + f"<div style='font-size:.72rem;color:#1F7A4D;font-weight:700;"
                              f"margin-top:4px'>+{max(0.0, gains.get(ev.rule_id, 0)):.1f} pts</div>",
                            unsafe_allow_html=True,
                        )
                    st.markdown(
                        f"<div style='font-size:.78rem;color:{MUTED}'>Detected: "
                        f"<span class='mg-diff-old'>{_e((ev.outcome.detected or 'nothing')[:90])}</span>"
                        f"<br>Suggested: <span class='mg-diff-new'>{_e(suggest_fix(ev, outcome))}</span>"
                        "</div>",
                        unsafe_allow_html=True,
                    )

        with sim_right:
            projected = simulate(outcome, fixed)
            delta = projected.overall - outcome.score.overall
            st.plotly_chart(
                charts.what_if_gauge(outcome.score.overall, projected.overall),
                use_container_width=True,
            )
            st.markdown(
                f"""<div class="mg-card" style="text-align:center">
                <div style="font-size:.7rem;font-weight:800;letter-spacing:.12em;color:{MUTED}">
                    PROJECTED VERDICT</div>
                <div style="margin:6px 0">{c.verdict_badge(outcome.verdict.value)}
                    &nbsp;→&nbsp; {c.verdict_badge(projected.verdict.value)}</div>
                <div style="font-size:.82rem;color:{MUTED}">{len(fixed)} of {len(findings)}
                    finding(s) remedied · <b style="color:#1F7A4D">{delta:+.1f} points</b></div>
                </div>""",
                unsafe_allow_html=True,
            )
            if not fixed:
                st.caption("Tick findings on the left to see the projected outcome.")
            elif projected.verdict.value == "COMPLIANT":
                st.success("With these corrections the label would screen as compliant.", icon="✅")

        st.divider()
        c.section_header(
            "Drafted compliant declaration block",
            "Values that already passed are reused; the unit sale price is computed from "
            "the detected MRP and net quantity; everything else is a marked placeholder.",
        )
        draft = draft_declaration_block(outcome, check_by_field)
        d_left, d_right = st.columns([1.1, 1], gap="large")
        with d_left:
            png = render_draft_png(draft)
            st.image(png, use_container_width=True)
        with d_right:
            text_block = "\n".join(line.text for line in draft)
            st.code(text_block, language=None)
            dl1, dl2 = st.columns(2)
            dl1.download_button(
                "⬇️ Draft (.txt)", text_block.encode("utf-8"),
                file_name="declaration_draft.txt", use_container_width=True,
            )
            dl2.download_button(
                "⬇️ Draft (.png)", png, file_name="declaration_draft.png",
                mime="image/png", use_container_width=True, type="primary",
            )
            st.caption(
                "Advisory draft. The wording follows Rule 6 of the LMPC Rules, 2011 as "
                "encoded in the rule repository; verify against the Gazette text before printing."
            )

# --------------------------------------------------------------------------- #
# Cross-source
# --------------------------------------------------------------------------- #
with tabs[6]:
    st.markdown("#### Package versus e-commerce listing")

    if outcome.comparison is None:
        st.info(
            "No e-commerce listing was supplied. Upload a screenshot of the product "
            "listing with category “E-Commerce Listing Screenshot” to enable "
            "cross-source comparison under Rule 6(10) and Rule 18(1).",
            icon="ℹ️",
        )
    else:
        comparison = outcome.comparison

        c.metric_row([
            ("Consistency", f"{comparison.consistency_score:.0f}",
             "Agreement across sources", BRAND),
            ("Mismatches", len(comparison.mismatches), "Fields that disagree", "#B3261E"),
            ("Need review", len(comparison.reviews), "Similar but not identical", "#B88400"),
            ("Missing on listing", len(comparison.missing_on_listing),
             "Rule 6(10) declarations absent", "#D9480F"),
        ])

        if comparison.price_exceeds_mrp:
            st.error(
                " ".join(comparison.notes)
                + " Rule 18(1) prohibits sale above the declared retail sale price.",
                icon="🚨",
            )

        st.write("")
        rows = []
        for item in comparison.comparisons:
            rows.append({
                "Field": item.field.label,
                "Packaging": item.package_value or "—",
                "Online listing": item.listing_value or "—",
                "Result": f"{item.icon} {item.result}",
                "Detail": item.detail,
            })
        st.dataframe(rows, hide_index=True, use_container_width=True)

        if comparison.missing_on_listing:
            st.warning(
                "Not displayed on the listing: "
                + ", ".join(f.label for f in comparison.missing_on_listing)
                + ". Rule 6(10) requires an e-commerce entity to display the "
                "declarations in Rule 6(1), except the month and year of manufacture.",
                icon="⚠️",
            )

# =========================================================================== #
# 5. Save
# =========================================================================== #
st.divider()
st.subheader("4 · Record this inspection")

if st.session_state.get("mg_saved_reference"):
    st.success(
        f"Saved as inspection **{st.session_state['mg_saved_reference']}**. "
        "It now appears on the dashboard, in history and in the violations queue.",
        icon="✅",
    )
    action_cols = st.columns(3)
    if action_cols[0].button("Open in history", use_container_width=True):
        st.switch_page("metriguard/app_pages/history.py")
    if action_cols[1].button("Generate report", use_container_width=True, type="primary"):
        st.switch_page("metriguard/app_pages/reports.py")
    if action_cols[2].button("Start another inspection", use_container_width=True):
        for key in (
            SESSION_UPLOADS, SESSION_CALIBRATION, SESSION_SCENARIO,
            "mg_active_result", "mg_saved_reference",
        ):
            st.session_state.pop(key, None)
        st.rerun()
else:
    st.caption(
        "Saving stores the images, OCR output, extracted declarations, every rule "
        "outcome and the evidence crops, and makes the findings available for review."
    )
    if st.button("💾 Save inspection to the repository", type="primary",
                 use_container_width=True):
        try:
            inspection_id, reference = persist_inspection(
                outcome,
                user_id=user["id"] if user else None,
                username=user["username"] if user else "unknown",
                location=st.session_state.get("mg_pending_location", ""),
                remarks=st.session_state.get("mg_pending_remarks", ""),
                is_demo=bool(st.session_state.get(SESSION_SCENARIO)),
            )
            set_active_inspection(inspection_id)
            st.session_state["mg_saved_reference"] = reference
            st.rerun()
        except Exception as exc:
            st.error(f"The inspection could not be saved: {exc}", icon="🚫")

c.app_footer()
