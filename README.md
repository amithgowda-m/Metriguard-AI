# ⚖️ MetriGuard AI

### Legal Metrology Compliance Inspector — automated screening of packaged commodity labels under the Legal Metrology (Packaged Commodities) Rules, 2011

> **AI reads the package. The rule engine checks it. Evidence explains the finding. The inspector decides. The system writes the report.**

[![Python 3.14](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/downloads/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.63-FF4B4B.svg)](https://streamlit.io)
[![Tests](https://img.shields.io/badge/tests-233%20passing-2F6F4E.svg)](#12-testing)
[![Licence](https://img.shields.io/badge/licence-MIT-informational.svg)](LICENSE)

---

## Table of contents

0. [What's new: field-ready upgrade](#-whats-new-field-ready-upgrade)

1. [The problem](#1-the-problem)
2. [The solution](#2-the-solution)
3. [Quick start (60 seconds)](#3-quick-start-60-seconds)
4. [Full local setup](#4-full-local-setup)
5. [How to use it — live inspection](#5-how-to-use-it--live-inspection)
6. [How to use it — the five demo scenarios](#6-how-to-use-it--the-five-demo-scenarios)
7. [How to photograph a package](#7-how-to-photograph-a-package)
8. [How everything works](#8-how-everything-works)
9. [The legal rule engine](#9-the-legal-rule-engine)
10. [The evidence chain](#10-the-evidence-chain)
11. [Deploying to Streamlit Community Cloud](#11-deploying-to-streamlit-community-cloud)
12. [Testing](#12-testing)
13. [Project structure](#13-project-structure)
14. [Technology choices and why](#14-technology-choices-and-why)
15. [Implementation status](#15-implementation-status)
16. [Known limitations](#16-known-limitations)
17. [Legal scope and disclaimer](#17-legal-scope-and-disclaimer)
18. [Future roadmap](#18-future-roadmap)

---

## ✨ What's new: field-ready upgrade

| Feature | What it does | Where |
| --- | --- | --- |
| 🩹 **Domain OCR repair** | A noisy-channel corrector restricted to the closed vocabulary of Legal Metrology declarations. It fixes OCR slips such as `Net Quantiw` → `Net Quantity` and `(inclusive ₹fall taxes)` → `(inclusive of all taxes)`, using a weighted edit distance where known glyph confusions (`o↔₹`, `l↔I↔\|`, `w↔ty`, `d↔ri`) are cheap. Brand names, addresses and numbers are never rewritten, and the raw reading is kept for audit. This alone moved demos 1 and 5 from a false *Non-compliant* to the correct *Compliant*. | `metriguard/perception/ocr_correction.py` |
| 🛡️ **Reliability gate** | Scores how much of the OCR output reads as plausible label text. Below the threshold (`OCR_PLAUSIBILITY_MIN`, default 45%), no finding of non-compliance is asserted: failures become review items and the verdict is **Inconclusive, re-photograph**. An unreadable photo is never evidence that a declaration is absent. | `metriguard/pipeline.py` |
| 🗂️ **Real-products dataset** | `import_json_front.py` / `import_json_back.py` download about 200 real photographs of Indian packaged products, with crowd-sourced ground truth, from Open Food Facts at full resolution. Any of them can be loaded into a live inspection, and the result is checked against the ground truth. | *New Inspection → Real products dataset* |
| 🧪 **Field benchmark** | Runs the live pipeline over the whole dataset and reports readability, brand recall, net-quantity accuracy, reliability-gate behaviour and panel coverage. It includes an **A/B comparison of OCR engines** and a product gallery. Results are cached incrementally by image hash. | *Intelligence → Field Benchmark*, `scripts/run_benchmark.py` |
| 🛰️ **Pluggable OCR engines** | The custom MLP engine stays the default (offline, trained from scratch). RapidOCR (PP-OCR) is an optional extra that is far more robust on real phone photos. You choose per inspection; the rule engine is identical either way. | `metriguard/perception/ocr_engine.py`, `requirements-extras.txt` |
| 🛠️ **Fix-it simulator** | Tick the findings a manufacturer would fix to see the re-computed score and verdict, per-finding point gains, and suggested corrective wording. It also auto-drafts a compliant declaration block (PNG/TXT), computing the **unit sale price** from the detected MRP and quantity. | *New Inspection → Fix-it Simulator* |
| 📡 **Risk radar** | Risk-based inspection targeting. Manufacturers are ranked by compliance gap, severity, repeat breaches of the same rule and recency, with an explainable "why" for each entity and a priority queue. | *Intelligence → Risk Radar* |
| 🎨 **New interface** | Landing page with one-click role access, a dark institutional sidebar, score-ring verdicts, a live pipeline stepper, panel-coverage and reliability insight cards, and a refreshed visual system. | `metriguard/ui/` |

---

## 1. The problem

Every packaged commodity sold in India must carry mandatory declarations under the
**Legal Metrology Act, 2009** and the **Legal Metrology (Packaged Commodities) Rules,
2011** — manufacturer/packer/importer name and address, net quantity, maximum retail
price, month and year of manufacture, consumer care details, country of origin for
imports, and more, each in a prescribed format, font size and placement.

Enforcement is manual. An officer physically picks up a pack, reads the label, and
judges compliance. With the volume and variety of products on shelves and on
e-commerce platforms, coverage is inevitably thin. Missing declarations, unreadable
print, improper MRP declarations and listing/packaging mismatches are common and
largely undetected.

## 2. The solution

MetriGuard AI is a web application that an enforcement officer points at a package.
It reads the label, extracts the statutory declarations, evaluates them against a
**versioned, citable rule repository**, and produces findings that are each traceable
back to the exact pixels they came from — then gets out of the way and lets the
officer decide.

**What makes it credible rather than a demo toy:**

| Principle | How it is enforced |
| --- | --- |
| **Custom ML is never the legal authority** | Compliance is decided by deterministic Python validators. Our custom-trained ML models handle character OCR and gap-fill field retrieval, and every retrieved value must appear verbatim in the OCR text. |
| **No invented law** | Every rule carries `rule_id`, `legal_reference`, `requirement`, `source` and `version`, transcribed from the official rules text (a copy is in [`legal/`](legal/)). |
| **Pixels are not millimetres** | Font size is reported in **pixels**. It is converted to millimetres **only** when the inspector supplies a physical calibration. Otherwise the result is `REQUIRES FIELD VERIFICATION` — never a fabricated violation. |
| **Uncertainty is surfaced, not hidden** | Where automated determination is unreliable the answer is `REQUIRES HUMAN REVIEW`, not a false accusation. |
| **Every finding can prove itself** | Each violation stores a cropped, outlined region of the **original** photograph plus the OCR text, extracted value, applicable rule and validation result. |
| **The human is authoritative** | AI flags. The inspector confirms, dismisses or refers for field verification. Every decision is recorded and audited. |

---

## 3. Quick start (60 seconds)

```bash
git clone https://github.com/angadgota01/Metriguard-AI.git
cd Metriguard-AI

python3.14 -m venv venv           # or: uv venv --python 3.14 venv
source venv/bin/activate          # Windows: venv\Scripts\activate

pip install -r requirements.txt
streamlit run app.py
```

Open <http://localhost:8501> and click **🧑‍💼 Inspector** under *One-click demo access*.
Then go to **🔍 New Inspection → 🎬 Demonstration scenarios**, load **Demo 2: Missing
mandatory declarations**, and press **▶ Analyse**. Afterwards, open the **🛠️ Fix-it
Simulator** tab.

You will see live OCR, extracted declarations, the rules that applied, the findings
raised, and an evidence crop for each one, in about half a second.

> **No API key or pretrained external models required.** Both the character OCR model
> and the field-retrieval model are custom-trained locally from scratch and run
> completely offline.

### Optional: real products, second OCR engine, field benchmark

```bash
# Optional pretrained OCR engine (--no-deps is required, see the file header)
pip install --no-deps -r requirements-extras.txt

# Download ~200 real Indian packaged-product photos from Open Food Facts
python import_json_front.py
python import_json_back.py

# Pre-compute the field benchmark for both engines (or run it from the UI)
python scripts/run_benchmark.py --engine custom --engine rapidocr
```

Then open **Intelligence → 🧪 Field Benchmark**, or load any real product from
**New Inspection → 🗂️ Real products dataset**.

---

## 4. Full local setup

### Prerequisites

| Requirement | Notes |
| --- | --- |
| **Python 3.14** | Non-negotiable. Verify with `python3.14 --version`. |
| ~600 MB disk | Mostly OCR models (~32 MB) and scientific wheels. |
| System packages | Only `libgl1` and `libglib2.0-0` (listed in `packages.txt`, installed automatically on Streamlit Cloud). Most Linux desktops already have them; macOS and Windows need nothing. No Tesseract, no CUDA. |

### Step by step

```bash
# 1. Clone
git clone https://github.com/Shreyas-learn/metriguard-ai.git
cd metriguard-ai

# 2. Create an isolated environment on Python 3.14
python3.14 -m venv venv
source venv/bin/activate

# 3. Confirm you are on 3.14
python --version          # must print Python 3.14.x

# 4. Install
pip install --upgrade pip
pip install -r requirements.txt

# 5. (Optional) configure the LLM assist
cp .env.example .env
#    edit .env and set PROVIDER=gemini plus GEMINI_API_KEY=...
#    leave PROVIDER=none to run entirely offline

# 6. Run
streamlit run app.py
```

On first launch the application will:

1. create `data/metriguard.db` (SQLite) and all 13 tables,
2. seed four demonstration user accounts,
3. mirror the JSON rule repository into the database,
4. run the five demo scenarios **through the real pipeline** and store the results
   (this takes about 5 seconds and is why the dashboard is populated immediately).

### ⚠️ If your venv picks up the wrong packages

If `pip install` succeeds but imports fail with `ModuleNotFoundError` for a package
you just installed, check for a global `PYTHONPATH`:

```bash
echo $PYTHONPATH
```

If it points at another Python's `site-packages` (a common Homebrew setup), it will
shadow your virtual environment. Run commands with it cleared:

```bash
env -u PYTHONPATH streamlit run app.py
```

…or remove the `export PYTHONPATH=...` line from your `~/.zshrc` / `~/.bashrc`.

### ⚠️ `ImportError: libGL.so.1` on Linux

The OpenCV build that `rapidocr` requires links system graphics libraries. On a
slim Linux container (including Streamlit Cloud) install them:

```bash
sudo apt-get install -y libgl1 libglib2.0-0
```

On Streamlit Cloud this is automatic — `packages.txt` in the repository root does it
for you. If you ever see this error there, confirm `packages.txt` is present and
reboot the app from **Manage app → Reboot**.

Never pin `opencv-python` *and* `opencv-python-headless` together: both install into
the same `cv2/` directory and whichever lands last wins, which is exactly how this
bug reached production.

### Demonstration accounts

| Username | Password | Role | Can do |
| --- | --- | --- | --- |
| `admin` | `admin123` | Administrator | Everything, including user management and deletion |
| `senior` | `senior123` | Senior Inspector | Inspect, review, override, delete, view audit |
| `inspector` | `inspect123` | Inspector | Inspect, review findings, generate reports |
| `viewer` | `viewer123` | Viewer | Read-only |

These are published deliberately: the deployed instance holds only synthetic data.

---

## 5. How to use it — live inspection

### Step 1 · Choose your images

Go to **🔍 New Inspection**. There are three ways to get images in:

#### 📤 Upload images
Drag in one or more photographs (JPG, PNG, WEBP, BMP — max 10 MB each). Assign each
one to the face of the package it shows. The category matters: images marked
**Front** or **MRP close-up** are treated as the principal display panel for the
placement check under Rule 8(1).

#### 📸 Take a photo *(live capture)*
Photograph the package directly with your device camera — phone, laptop or webcam.
Choose what the photo shows, then **➕ Add this photo**. Take another for the next
face; captures accumulate into the same inspection. Duplicates are detected by
content hash and skipped.

> Camera capture needs a secure context. It works on the **deployed HTTPS app** and on
> **localhost**, but browsers block it over plain HTTP on a remote host.

#### 🎬 Demonstration scenarios
Five prepared scenarios — see [section 6](#6-how-to-use-it--the-five-demo-scenarios).

All staged images appear in a strip below with a **Remove** button each. If none is
marked *Front*, you get a warning explaining what that costs you.

### Step 2 · Set analysis options

**Inspection particulars** — location/premises and your remarks. Both appear in the
report.

**Physical calibration (Rule 7 font size)** — optional but powerful. A photograph
carries no physical scale, so without this the font-size check honestly returns
*"physical size cannot be reliably determined — field verification required."*
Supply the real package dimensions and the app computes the principal display panel
area under Rule 7(4), looks up the required minimum height in Rule 7 Table-I, and
reports an **estimated** millimetre height against it. It tells you live what the
threshold will be, e.g.:

> Principal display panel area **432 cm²** (100 < A ≤ 500 cm²) → Rule 7 Table-I
> requires a minimum character height of **2.5 mm**.

**LLM extraction assist** — only offered when a key is configured. Off by default.

### Step 3 · Analyse

Press **▶ Analyse**. Typical time is 0.4–1.0 s per image. You then get six tabs:

| Tab | What it shows |
| --- | --- |
| **📊 Summary** | Verdict banner, compliance indicator with its four weighted components, readability gauge, product classification with its evidence, per-image quality metrics and actionable capture advice |
| **🏷️ Declarations** | Checklist of all 15 declaration fields with detected value, confidence, provenance and the rule outcome that assessed it; confidence chart; every price value found |
| **🔬 OCR Evidence** | **Pick any recognised text element and see it highlighted on the image**, with the evidence crop from the original photo, bounding box, character height and which declaration it produced. Also shows the original vs processed image and every preprocessing step applied |
| **📜 Rules Applied** | Every rule, whether it applied and *why*, the requirement, what was detected and the assessment |
| **🚨 Findings & Evidence Chain** | Each finding with severity, requirement, detection, basis, recommended action, confidence meter and its evidence crop |
| **🛒 Cross-source** | Package vs e-commerce listing comparison table (only when a listing screenshot was supplied) |

### Step 4 · Record and review

**💾 Save inspection** persists images, OCR, declarations, all rule outcomes,
findings and evidence crops. The dashboard, history, products and violations queue
update immediately.

Go to **🚨 Violations** to work the queue: open a finding, read its evidence chain
across four tabs (Finding / Evidence / Rule / Review history), then

- **✓ Confirm violation**
- **✕ Dismiss**
- **⚠ Requires field verification**
- **📝 Record a comment**
- **📎 Attach supporting evidence** (e.g. a field photograph)

Every decision records reviewer, timestamp, decision and comment, and is written to
the audit log.

### Step 5 · Generate the report

**📄 Reports** produces a **PDF** and an **editable DOCX** containing inspection
particulars, the score breakdown, every declaration, the full rule-by-rule
assessment, each finding with its embedded evidence crop, the human review
decisions, package photographs with quality metrics, a signature block and the legal
disclaimer. Reports are archived and retrievable.

---

## 6. How to use it — the five demo scenarios

Each scenario generates its label images **at runtime** and runs them through the
**same live pipeline** as a real upload. Nothing is pre-computed or hard-coded — you
can watch the OCR confidence values change. All images carry a visible
`SYNTHETIC DEMO LABEL — NOT A REAL PRODUCT` watermark.

| # | Scenario | What it demonstrates | Expected result |
| --- | --- | --- | --- |
| **1** | **Compliant packaged food** — rolled oats with every mandatory declaration, plus package dimensions for calibration | The clean path, and the **calibrated** Rule 7 font check resolving properly | ✅ `COMPLIANT`, 0 failures, ~99/100 |
| **2** | **Missing mandatory declarations** — snack pack with no MRP, no consumer care, no manufacture date, incomplete address | Detection of absent declarations with correct severities | 🚨 `NON-COMPLIANT`, 5 failures incl. 2 CRITICAL, ~13/100 |
| **3** | **Readability / font size concern** — cosmetic pack printed small and in low contrast | The system flagging readability and contrast but **refusing** to assert a font-size violation without calibration | ⚠️ `REVIEW REQUIRED` — font and contrast referred for field verification |
| **4** | **Package vs e-commerce listing** — coffee declaring ₹549 for 250 g, listing selling at ₹599 for 200 g | Cross-source comparison under Rule 6(10) and price-above-MRP under Rule 18(1) | 🚨 `NON-COMPLIANT` — listing inconsistency + missing listing declarations |
| **5** | **Imported commodity** — Swiss wafers with importer and country of origin | The **applicability engine** switching on import-only rules that are `NOT APPLICABLE` for domestic goods | ✅ `COMPLIANT`, import rules pass |

### Suggested 5-minute demo script

1. **Dashboard** — "20 inspections, every number computed from the database."
2. **New Inspection → Demo 2 → Analyse** — narrate the live pipeline as it runs.
3. **OCR Evidence tab** — select `MRP` text, show the highlight and the crop.
   *"This is the link between pixels and law."*
4. **Findings tab** — open a CRITICAL finding, show requirement → detection → basis →
   evidence → recommended action.
5. **Demo 3** — show the font check saying *"physical size cannot be reliably
   determined"*. **This is the trust moment** — the system refuses to fabricate.
6. **Demo 1** — supply calibration, show Rule 7 Table-I resolving to 2.5 mm and passing.
7. **Demo 4 → Cross-source tab** — the ₹599-vs-₹549 discrepancy table.
8. **Violations** — confirm a finding, add a comment.
9. **Reports** — generate the PDF, open it.
10. **Dashboard** — it has updated.

---

## 7. How to photograph a package

Good input is the single biggest factor in output quality. The app measures and
reports image quality, and tells you what to fix — but here is the short version.

### What to capture

| Priority | Face | Why |
| --- | --- | --- |
| 1 | **Front panel** | Brand, generic name, net quantity, MRP. Required for the Rule 8(1) placement check |
| 2 | **Back / side declaration block** | Manufacturer name and full address, dates, consumer care, country of origin |
| 3 | **MRP close-up** | When the price is printed small or on a sticker |
| 4 | **E-commerce screenshot** | Enables the Rule 6(10) / Rule 18(1) cross-source comparison |

### How to shoot

✅ **Do**

- Lay the pack flat on a **plain surface** in **even, diffuse light**
- Hold the camera **square to the label** — skew up to ~20° is auto-corrected, but square reads better
- **Fill the frame** with the panel you are capturing
- Take a **separate close-up** for small print rather than relying on one wide shot
- Shoot at your camera's normal resolution — the app downsamples to 1600 px internally

❌ **Avoid**

- Direct flash on glossy or laminated packaging (blows out printed contrast)
- Curved surfaces photographed edge-on — rotate the bottle and take two shots
- Shadows falling across the declaration block
- Reading declarations through a transparent wrapper or a liquid
- Motion blur — brace your hands or rest the phone

### Reading the quality feedback

After analysis the **Summary** tab shows per-image quality with specific advice such
as *"Image appears blurred — hold the camera steady and refocus"* or *"Label is
skewed by about 8° — shoot square-on."*

**Rule of thumb: if the readability indicator is below 60, re-shoot.** A low score
usually means a capture problem, not a labelling defect — and the app says so rather
than blaming the manufacturer.

---

## 8. How everything works

### The pipeline

```
        UPLOAD / CAMERA CAPTURE
                  ↓
        VALIDATION  (magic-byte sniff, size cap, decodability)
                  ↓
   ┌──────────── PERCEPTION ────────────┐
   │  preprocessing → OCR → quality      │   CustomML-OCR (MLP) + OpenCV
   └────────────────────────────────────┘
                  ↓   text + polygon + confidence
   ┌────────── INTERPRETATION ──────────┐
   │  regex/NLP extraction               │   CustomML-FieldRetriever
   │  product classification             │   (TF-IDF + LogisticRegression)
   │  e-commerce listing parse           │
   └────────────────────────────────────┘
                  ↓   structured declarations with provenance
   ┌──────────── COMPLIANCE ────────────┐
   │  applicability → validation         │   deterministic, versioned JSON
   │  scoring → violations               │
   └────────────────────────────────────┘
                  ↓
        EVIDENCE  (crop from the ORIGINAL photograph)
                  ↓
        HUMAN REVIEW  ← the inspector decides
                  ↓
        PDF / DOCX REPORT
```

### Stage 1 — Perception

**Preprocessing** ([`perception/preprocessing.py`](metriguard/perception/preprocessing.py))

- Resize so the longest side is ≤ 1600 px (never upscales)
- Estimate skew from near-horizontal Hough lines; deskew if between 0.7° and 20°,
  expanding the canvas so nothing is clipped
- CLAHE on the L channel (lifts local contrast on glossy packaging without blowing
  out bright regions), bilateral denoise, unsharp mask

**Coordinate integrity is the subtle part.** Preprocessing changes geometry, so OCR
boxes are in *processed* coordinates — but evidence must show the *original*
photograph. Every geometric operation is accumulated into a single affine matrix and
inverted on the way back out, so a crop always lands on the right pixels of the
untouched original. The original array is never mutated.

**OCR** ([`perception/ocr_engine.py`](metriguard/perception/ocr_engine.py), [`ml/char_ocr.py`](metriguard/ml/char_ocr.py)) — **`CustomMlOcrEngine`**, a self-made, custom-trained ML OCR pipeline (replacing pretrained RapidOCR / PP-OCRv6 and Tesseract). It uses OpenCV dual-polarity adaptive thresholding (dark-on-light and light-on-dark text), connected-component row/phrase grouping, vertical-part merging, and touching-character splitting, followed by batch inference with a custom-trained **Multi-Layer Perceptron (`MLPClassifier`)**. Returns text, confidence, a 4-point polygon and character height per region, sorted into reading order.

### Custom Self-Made ML Models (`metriguard/ml/`)

All pretrained third-party ML models have been removed. MetriGuard AI trains and runs two supervised `scikit-learn` models locally via [`metriguard/ml/train.py`](metriguard/ml/train.py):

1. **Character Recognition Neural Network (`CustomMlOcrEngine` — [`char_ocr_mlp.joblib`](metriguard/ml/models/char_ocr_mlp.joblib))**
   - **Type:** Multi-Layer Perceptron (`sklearn.neural_network.MLPClassifier`, hidden layers `(256, 128)`, ReLU activation, Adam optimizer, early stopping).
   - **Input & Features:** Segmented binary glyph masks normalized to `626`-dimensional feature vectors ([`ml/char_features.py`](metriguard/ml/char_features.py)): `24×24` normalized pixel patch (`576`), horizontal projection profile (`24`), vertical projection profile (`24`), plus aspect ratio and fill ratio (`2`).
   - **Training Dataset:** **17,216 synthetic glyph images** (`15,150` train / `2,066` validation, 88%/12% stratified split) generated in memory across **79 character classes** (`0–9`, `A–Z`, `a–z`, and `.,:/()-+%&@'"#₹|!?`) and **24 font/size variants** (system Arial, Arial Bold, and Helvetica at `12–42` px) with random rotations (`-6°` to `+6°`), Gaussian blur, contrast jitter, and morphological dilation/erosion.
   - **Validation Accuracy:** **94.53%** on held-out augmented glyphs (`2.28 MB` serialized model).

2. **Field & Value Retriever (`CustomFieldRetriever` — [`field_retriever.joblib`](metriguard/ml/models/field_retriever.joblib))**
   - **Type:** Character n-gram `TfidfVectorizer` (`analyzer="char_wb"`, `ngram_range=(2, 5)`) + multinomial `LogisticRegression` classifier paired with prefix-stripping and numeric normalization.
   - **Input & Output:** Takes recognized OCR text lines, classifies each into a statutory `DeclarationField` (or `NONE`), and extracts the corresponding field value with confidence and pixel provenance (`SourceRef`).
   - **Training Dataset:** **4,776 synthetic & OCR-noise-augmented label lines** (`3,820` train / `956` validation, 80%/20% stratified split) modeled on Indian packaged-commodity declarations.
   - **Validation Accuracy:** **100.00%** on held-out label lines (`0.52 MB` serialized model).

To retrain both models from scratch:

```bash
python3 -m metriguard.ml.train
```

**Quality** ([`perception/quality.py`](metriguard/perception/quality.py)) — variance
of Laplacian (sharpness), RMS contrast, triangular brightness score peaking at
mid-grey, skew penalty, and a weighted composite with human-readable issues.

### Stage 2 — Interpretation

**Extraction** ([`interpretation/extractor.py`](metriguard/interpretation/extractor.py))
runs two passes per field:

1. **Inline** — label and value in one OCR box (`"MRP Rs. 249.00"`)
2. **Adjacent** — label in one box, value in the next 1–2 (`"Net Quantity:"` / `"500 g"`)

Confidence blends pattern strength with OCR confidence and penalises adjacency.
**Every extracted value keeps a pointer to the exact OCR box it came from** — that
provenance is what makes the evidence chain real.

The regex library ([`interpretation/patterns.py`](metriguard/interpretation/patterns.py))
is tuned for Indian labels: `₹`/`Rs.`/`Rs`/`INR`, all the abbreviations of
"manufactured" (`Mfd`, `Mfg`, `Manf`, `MFD BY`), 1800-series toll-free numbers, +91
mobiles, Indian digit grouping (`1,20,000`), and OCR digit confusions (`O`→`0`,
`l`/`I`→`1`).

**Classification** ([`interpretation/classifier.py`](metriguard/interpretation/classifier.py))
uses weighted keyword evidence across 8 categories. Confidence accounts for both
absolute evidence and margin over the runner-up. **Below 0.35 it returns `UNKNOWN`**,
which the applicability engine routes to human review rather than guessing.

**Custom ML field-retrieval assist** ([`interpretation/llm.py`](metriguard/interpretation/llm.py), [`ml/field_retriever.py`](metriguard/ml/field_retriever.py))
runs locally with zero external API calls and is bounded by three hard constraints:

1. It only fills missing fields or upgrades low-confidence unlabelled heuristic hits (`< 0.70`)
2. Every proposed value must appear **verbatim in the OCR text** (alphanumeric
   comparison) or it is discarded as ungrounded
3. It never overwrites high-confidence labelled regex matches and is never asked
   whether a product is compliant

### Stage 3 — Compliance

**Applicability runs first** ([`compliance/applicability.py`](metriguard/compliance/applicability.py)).
Not every declaration applies to every product — country of origin is for imports,
"best before" for perishables. Evaluating an inapplicable rule would manufacture a
false violation. Conditions return `True` / `False` / **`None`**, where `None` means
*"cannot be determined"* and escalates to `HUMAN_REVIEW`.

**Validation** ([`compliance/validators.py`](metriguard/compliance/validators.py)) —
one pure function per rule, `(EvaluationContext) -> CheckOutcome`. Registered by
name and referenced from the rule JSON, so legal logic never leaks into the UI.

**Scoring** ([`compliance/scoring.py`](metriguard/compliance/scoring.py)):

| Component | Weight |
| --- | --- |
| Declaration completeness | 40% |
| Content validation | 25% |
| Readability indicator | 20% |
| Cross-source consistency | 15% |

Pass counts full, human-review counts **half** (a question is not a proven defect),
failure counts zero, and inapplicable rules are excluded. A severity penalty is then
subtracted so one CRITICAL failure is not averaged away by many passes.

A lone LOW-severity failure yields `REVIEW REQUIRED`, not `NON-COMPLIANT` — a missing
unit sale price is a matter for advice, not an enforcement conclusion.

### Data model

13 tables: `users`, `products`, `inspections`, `inspection_images`, `ocr_results`,
`declarations`, `rules`, `compliance_checks`, `violations`, `evidence`,
`review_decisions`, `reports`, `audit_logs`.

Image bytes live in the database as BLOBs rather than on disk. On Streamlit Cloud the
filesystem is ephemeral and loose files desynchronise from rows after a restart;
keeping everything in one SQLite file makes the store self-contained. Every column
type is PostgreSQL-portable — migration is a `DATABASE_URL` change.

---

## 9. The legal rule engine

**22 machine-evaluated rules**, all in one versioned JSON file:
[`metriguard/compliance/rules/lmpc_2011.json`](metriguard/compliance/rules/lmpc_2011.json).
Legal requirements live there and **nowhere else in the codebase**.

Every rule carries: `rule_id`, `legal_reference`, `title`, `requirement`,
`applicability`, `applicability_spec`, `validator`, `severity`, `category`,
`recommended_action`, `source`, `version`.

| Rule | Legal reference | Requirement | Severity |
| --- | --- | --- | --- |
| LM-PC-001 | Rule 6(1)(a) | Manufacturer / packer name and address | CRITICAL |
| LM-PC-002 | Rule 6(1)(a), 10(1) | Importer name and address *(imports)* | CRITICAL |
| LM-PC-003 | Rule 6(1)(aa) | Country of origin *(imports)* | HIGH |
| LM-PC-004 | Rule 6(1)(b) | Common or generic name | HIGH |
| LM-PC-005 | Rule 6(1)(c) | Net quantity declaration | CRITICAL |
| LM-PC-006 | Rule 6(1)(c) | Net quantity in standard units | MEDIUM |
| LM-PC-007 | Rule 6(1)(d) | Month and year of manufacture | HIGH |
| LM-PC-008 | Rule 6(1)(da) | Best before / use by *(perishables)* | HIGH |
| LM-PC-009 | Rule 6(1)(e) | Retail sale price (MRP) | CRITICAL |
| LM-PC-010 | Rule 6(1)(e) | MRP declared inclusive of all taxes | MEDIUM |
| LM-PC-011 | Rule 6(1)(e) | MRP in Indian currency | MEDIUM |
| LM-PC-012 | Rule 6(1)(e), 18(2) | Single unambiguous MRP | HIGH |
| LM-PC-013 | Rule 6(2) | Consumer care name, address, phone, email | HIGH |
| LM-PC-014 | Rule 6(11) | Unit sale price | LOW |
| LM-PC-015 | Rule 7(2) + Table-I | Minimum character height | MEDIUM |
| LM-PC-016 | Rule 7(3) | Width ≥ ⅓ of height | LOW |
| LM-PC-017 | Rule 9(1)(a) | Legible and prominent | MEDIUM |
| LM-PC-018 | Rule 9(1)(b) | Contrasting colour for price/quantity | MEDIUM |
| LM-PC-019 | Rule 9(4) | Hindi or English | LOW |
| LM-PC-020 | Rule 8(1) | Declarations on the principal display panel | LOW |
| LM-PC-021 | Rule 6(10) | Mandatory declarations on e-commerce listings | HIGH |
| LM-PC-022 | Rule 6(10), 18(1) | Package/listing consistency; no sale above MRP | HIGH |

### Rule 7 Table-I, as implemented

| Principal display panel area | Minimum height | If blown / formed / moulded |
| --- | --- | --- |
| A ≤ 50 cm² | 1.0 mm | 1.5 mm |
| 50 < A ≤ 100 cm² | 1.5 mm | 3.0 mm |
| 100 < A ≤ 500 cm² | 2.5 mm | 4.0 mm |
| 500 < A ≤ 2500 cm² | 4.0 mm | 6.0 mm |
| A > 2500 cm² | 6.0 mm | 6.0 mm |

Panel area per Rule 7(4): rectangular = height × width; cylindrical = 40% × height ×
circumference; other = 40% of total surface.

**Source:** Legal Metrology (Packaged Commodities) Rules, 2011 — G.S.R. 202(E) dated
07.03.2011, as amended up to 31.10.2021. A text extract is retained at
[`legal/LMPC_Rules_2011_source_text.txt`](legal/) and the in-app **📜 Rule Repository**
page shows every rule with its source, plus a JSON download.

---

## 10. The evidence chain

The centrepiece. For every finding:

```
IMAGE → OCR → EXTRACTED FIELD → APPLICABLE RULE → VALIDATION
      → FINDING → INSPECTOR DECISION → REPORT
```

Click any violation and you get:

1. The **original photograph** (never the preprocessed derivative)
2. The **highlighted evidence region**, cropped with context padding — a crop of just
   `249.00` proves nothing; `MRP Rs. 249.00 (incl. of all taxes)` is evidence
3. The **OCR text** and its confidence
4. The **extracted value** and its provenance (Regex / Heuristic / LLM Assist)
5. The **applicable rule** with its legal reference and full requirement
6. The **validation result** and the reasoning behind it
7. The **automated confidence** meter
8. The **recommended action**
9. The **review history** — who decided what, when, and why

When a declaration is **missing** there is no region to crop, so the system attaches
the full panel it examined, captioned *"No matching declaration was located on
&lt;filename&gt;. Panel examined in full."* — completing the chain honestly rather
than leaving a gap.

---

## 11. Deploying to Streamlit Community Cloud

The repository is deployment-ready.

`packages.txt` installs two small apt packages (`libgl1`, `libglib2.0-0`) that the
OpenCV build requires. They install in seconds — unlike Tesseract, which this project
deliberately avoids.

### Step 1 · Push to GitHub

```bash
git init
git add .
git commit -m "MetriGuard AI - Legal Metrology Compliance Inspector"
git branch -M main
git remote add origin https://github.com/Shreyas-learn/metriguard-ai.git
git push -u origin main
```

> `.env`, `data/*.db` and `.streamlit/secrets.toml` are **gitignored**. Never commit
> an API key.

### Step 2 · Create the app

1. Go to <https://share.streamlit.io> and sign in with GitHub
2. **New app** → **Deploy a public app from GitHub**
3. Repository: `Shreyas-learn/metriguard-ai` · Branch: `main` · Main file: `app.py`
4. Open **Advanced settings** and set **Python version → 3.14**

   *(Community Cloud sets the Python version in this dialog, not via `runtime.txt`,
   and it cannot be changed after deployment — you would have to delete and redeploy.)*

### Step 3 · Configure secrets *(optional)*

Still in **Advanced settings**, paste into **Secrets** (TOML):

```toml
PROVIDER = "none"
SEED_DEMO_DATA = "true"
```

To enable the optional LLM assist instead:

```toml
PROVIDER = "gemini"
MODEL = "gemini-3.5-flash-lite"
GEMINI_API_KEY = "your-key-here"
SEED_DEMO_DATA = "true"
```

Secrets can be edited later from **⋮ → Settings → Secrets** without redeploying.

### Step 4 · Deploy

Click **Deploy**. First build takes 3–6 minutes (mostly wheel downloads). You get a
public URL like `https://metriguard-ai.streamlit.app`.

### Step 5 · Verify

1. The sign-in page loads
2. **Sign in as Inspector** works
3. The dashboard shows seeded inspections
4. **New Inspection → Demo 2 → Analyse** produces findings
5. **Reports → Generate PDF** downloads

### Cloud constraints, honestly

| Constraint | Consequence | Mitigation |
| --- | --- | --- |
| Ephemeral filesystem | SQLite is recreated and re-seeded on restart/redeploy | Demo data regenerates automatically; set `DATABASE_URL` to managed PostgreSQL for persistence |
| ~1 GB RAM | Rules out torch/paddle OCR | RapidOCR on ONNX Runtime fits comfortably |
| Sleeps when idle | First visit after sleep takes ~30 s | Expected; warm it before a demo |
| CPU only | No GPU inference | Pipeline is CPU-native — ~0.4 s per image |

**Warm the app 5 minutes before demonstrating it.**

---

## 12. Testing

```bash
env -u PYTHONPATH venv/bin/python -m pytest tests/ -v
```

**233 tests, all passing**, in ~20 seconds.

| Module | Tests | Covers |
| --- | --- | --- |
| `test_rule_engine.py` | 20 | Ruleset integrity, every rule has a validator, applicability, imported-goods handling, a broken validator not aborting the run |
| `test_declaration_extraction.py` | 15 | All core fields, provenance, the `Mfg Date` regression, unit spellings, Devanagari |
| `test_mrp_detection.py` | 20 | Six MRP formats, unit-price separation, ambiguity → review not failure, OCR digit repair |
| `test_ocr_extraction.py` | 22 | Real OCR, reading order, **coordinate round-trip after deskew**, quality metrics, evidence cropping |
| `test_compliance_scoring.py` | 25 | Weights, verdict derivation, **Rule 7 Table-I against the Gazette**, uncalibrated font honesty |
| `test_report_generation.py` | 13 | Valid PDF/DOCX structure, embedded evidence, archive, review decisions in the report |
| `test_end_to_end.py` | 17 | Full acceptance workflow, all five scenarios, corrupt images, **LLM anti-hallucination** |
| `test_security.py` | 23 | bcrypt, salting, user enumeration resistance, RBAC matrix, audit resilience |
| `test_pages.py` | 22 | All nine pages render; **absolute-import regression guard** |
| `test_dependencies.py` | 20 | **Exactly one OpenCV dist pinned and installed**, `packages.txt` supplies `libgl1`/`libglib2.0-0`, manifest matches environment |

Notable regression guards:

- **`test_page_uses_absolute_imports`** — Streamlit executes page files as scripts, so
  `from ..core import x` raises `ImportError`. This bug broke every page and is now
  caught automatically.
- **`test_coordinates_map_back_to_the_original_after_deskew`** — guarantees evidence
  crops land on the right pixels after rotation.
- **`test_uncalibrated_font_check_refuses_to_claim_millimetres`** — locks in the core
  honesty guarantee.
- **`test_llm_assist_rejects_values_absent_from_the_ocr_text`** — locks in the
  anti-hallucination grounding check.

---

## 13. Project structure

```
metriguard-ai/
├── app.py                          # Entry point: config, auth gate, navigation
├── requirements.txt                # Pinned, Python 3.14 verified
├── pytest.ini
├── .env.example                    # Configuration template
├── .gitignore                      # Secrets and generated data excluded
├── .streamlit/config.toml          # Theme and server settings
│
├── metriguard/
│   ├── pipeline.py                 # End-to-end orchestration + persistence
│   │
│   ├── core/
│   │   ├── config.py               # st.secrets → env → .env → default
│   │   ├── enums.py                # Shared domain vocabulary
│   │   ├── models.py               # 13 SQLAlchemy tables
│   │   ├── database.py             # Engine, sessions, init + seed
│   │   ├── repository.py           # All dashboard/analytics queries
│   │   └── security.py             # bcrypt, RBAC, audit
│   │
│   ├── ml/
│   │   ├── char_features.py        # 626-d glyph normalization & feature extractor
│   │   ├── char_ocr.py             # CustomMlOcrEngine (CV segmenter + MLP)
│   │   ├── field_retriever.py      # CustomFieldRetriever (TF-IDF + LogReg)
│   │   ├── train.py                # Synthetic dataset generator & model trainer
│   │   └── models/                 # Trained .joblib model artifacts
│   │
│   ├── perception/
│   │   ├── preprocessing.py        # Resize, deskew, enhance + inverse transform
│   │   ├── ocr_engine.py           # Engine abstraction: custom MLP + optional RapidOCR
│   │   ├── ocr_correction.py       # Domain-lexicon OCR repair + text plausibility (gate)
│   │   └── quality.py              # Blur, contrast, brightness, skew, contrast
│   │
│   ├── interpretation/
│   │   ├── patterns.py             # Regex library for Indian labels
│   │   ├── extractor.py            # Structured extraction with provenance
│   │   ├── classifier.py           # Product category + import detection
│   │   ├── ecommerce.py            # Listing parse + cross-source diff
│   │   └── llm.py                  # Local CustomML field-retrieval assist
│   │
│   ├── compliance/
│   │   ├── rules/lmpc_2011.json    # ← THE legal source of truth (22 rules)
│   │   ├── context.py              # EvaluationContext / CheckOutcome
│   │   ├── applicability.py        # Which rules apply, and why
│   │   ├── validators.py           # One deterministic function per rule
│   │   ├── engine.py               # Loader, evaluator, DB mirror
│   │   ├── scoring.py              # Transparent published methodology
│   │   ├── remediation.py          # Fix-it simulator: what-if score + drafted wording
│   │   └── risk.py                 # Explainable risk-based inspection targeting
│   │
│   ├── dataset/
│   │   ├── off_dataset.py          # Open Food Facts India loader, ground-truth matching
│   │   └── benchmark.py            # Incremental field benchmark over real photos
│   │
│   ├── vision/
│   │   ├── font_analysis.py        # Rule 7 Table-I + honest calibration
│   │   ├── readability.py          # Machine-generated indicator
│   │   └── annotate.py             # Box drawing, evidence cropping
│   │
│   ├── reporting/
│   │   ├── data.py                 # Shared payload for both renderers
│   │   ├── pdf.py                  # ReportLab
│   │   └── docx_report.py          # python-docx
│   │
│   ├── ui/
│   │   ├── theme.py                # Palette + CSS
│   │   ├── components.py           # Cards, badges, evidence chain
│   │   ├── charts.py               # Plotly builders
│   │   └── state.py                # Session, cached resources, permissions
│   │
│   ├── demo/
│   │   ├── generator.py            # Synthetic labels rendered at runtime
│   │   └── seed.py                 # Seeds via the real pipeline
│   │
│   └── app_pages/                  # 9 Streamlit pages
│       ├── dashboard.py    inspection.py   history.py
│       ├── violations.py   products.py     reports.py
│       └── analytics.py    rules.py        settings.py
│
├── tests/                          # 177 tests
├── legal/                          # Official rules text extract
└── docs/                           # Architecture, rule engine, deployment, …
```

---

## 14. Technology choices and why

| Layer | Choice | Why this and not the obvious alternative |
| --- | --- | --- |
| **Language** | Python 3.14 | Required. Every dependency verified to have a cp314 or pure-Python wheel — no source builds |
| **Framework** | Streamlit 1.63 | Single-process, no separate frontend/backend. `st.navigation` for multi-page with auth gating |
| **OCR** | **CustomMlOcrEngine** (MLP + OpenCV) | Self-made `MLPClassifier` (`(256, 128)`) trained from scratch on 17,216 synthetic glyph images (`2.28 MB`). Zero pretrained weights or external downloads |
| **Field Retrieval** | **CustomFieldRetriever** (TF-IDF + LogReg) | Self-made `TfidfVectorizer` + `LogisticRegression` trained on 4,776 label lines (`0.52 MB`). Runs locally offline with no external LLM API |
| **Vision** | opencv-python 5.0 | `cp37-abi3` wheels are forward-compatible with 3.14. One pinned build + `packages.txt` (`libgl1`, `libglib2.0-0`) is deterministic |
| **Database** | SQLite via SQLAlchemy 2.0 | Zero infrastructure; every type PostgreSQL-portable |
| **Charts** | Plotly 7 | Interactive, first-class Streamlit support |
| **PDF** | ReportLab Platypus | Precise control over an official-looking document |
| **DOCX** | python-docx | Genuinely editable output, as the brief requires |
| **Auth** | bcrypt (cost 12) | Standard, per-password salt |

**Deliberately not used:** torch, paddlepaddle, React/Node, Docker, Kubernetes,
message queues, external object storage. The brief asked for a working demo, not a
microservice estate.

---

## 15. Implementation status

**IMPLEMENTED**

- ✅ Image upload (multi-file) **and live camera capture**
- ✅ Preprocessing with reversible geometry and original preservation
- ✅ OCR with text, confidence, polygon and bounding box per region
- ✅ Interactive OCR viewer — select text, see it highlighted, see the crop
- ✅ Structured extraction of 15 declaration fields with full provenance
- ✅ Product classification and import detection with confidence
- ✅ Explicit applicability engine (MANDATORY / CONDITIONAL / NOT APPLICABLE / HUMAN REVIEW)
- ✅ 22-rule versioned, citable rule repository
- ✅ Deterministic validation, one function per rule
- ✅ Font-size analysis with honest calibrated/uncalibrated modes (Rule 7 Table-I)
- ✅ Readability indicator with published methodology and disclaimer
- ✅ Specialised MRP detection incl. multiple/conflicting values
- ✅ E-commerce listing comparison and Rule 18(1) price check
- ✅ Violation engine with severity and status lifecycle
- ✅ Full evidence chain with crops from the original photograph
- ✅ Human review — confirm / dismiss / field-verify / comment / attach evidence
- ✅ Transparent 4-component compliance score
- ✅ Dashboard, analytics, history, product profiles — all database-driven
- ✅ PDF and editable DOCX reports with embedded evidence
- ✅ Role-based access control, bcrypt auth, full audit trail
- ✅ 5 demo scenarios running through the live pipeline
- ✅ 177 automated tests
- ✅ Streamlit Community Cloud deployment-ready

**PARTIALLY IMPLEMENTED**

- ⚠️ **Font-size compliance** — measured in pixels; millimetres only with
  user-supplied calibration, and always labelled an estimate. *Deliberate.*
- ⚠️ **Principal display panel detection** — inferred from the user's image category
  rather than detected geometrically
- ⚠️ **Contrast check (Rule 9(1)(b))** — measures photographic contrast, which lighting
  affects; always routed to review
- ⚠️ **Language check (Rule 9(4))** — detects Latin and Devanagari; other Indian
  scripts are not recognised by the bundled model
- ⚠️ **E-commerce listing input** — accepts screenshots; no live marketplace scraping
- ⚠️ **Address completeness** — heuristic (PIN-code presence), not validated against
  a postal database

**NOT IMPLEMENTED**

- ❌ Barcode / QR / GTIN lookup
- ❌ Multi-language OCR beyond Latin + Devanagari
- ❌ Mobile native app (the web app is responsive and supports camera capture)
- ❌ Integration with any government enforcement system
- ❌ Automated marketplace crawling
- ❌ Perspective correction for strongly curved surfaces

---

## 16. Known limitations

**Perception**

- Optimised for flat, printed labels. Heavily curved, reflective or embossed
  surfaces reduce accuracy
- Handwritten or dot-matrix declarations are unreliable
- Very small print may not be recognised at all — and absence of recognition is
  reported as *not detected*, which the inspector must distinguish from *not present*

**Interpretation**

- Regexes are tuned for common Indian labelling conventions; unusual layouts may
  need a new pattern
- Classification uses keywords, not a trained model — deliberately, so it is
  auditable — and returns `UNKNOWN` rather than guessing

**Compliance**

- Only the rules listed in section 9 are automated. Many LMPC provisions
  (Schedules, commodity-specific quantity rules, advertisement rules) are not
- Physical measurements cannot be verified from a photograph, by definition

**Deployment**

- On Community Cloud the SQLite database does not survive a restart
- Single-process; not sized for concurrent multi-user enforcement work

**Security (prototype-grade)**

- No MFA, no lockout policy, no rate limiting, no encryption at rest
- Streamlit session state rather than signed server-side sessions
- Demo credentials published

---

## 17. Legal scope and disclaimer

> **This system performs automated screening only. It does not make legal
> determinations.**
>
> Findings are indicative and are intended to support, not replace, inspection by an
> authorised officer under the Legal Metrology Act, 2009 and the Legal Metrology
> (Packaged Commodities) Rules, 2011.
>
> Character heights estimated from photographs are **not field-verified
> measurements**. The readability indicator is a **machine-generated signal**, not a
> statutory measurement of legibility under Rule 9(1)(a). The compliance indicator is
> a triage aid, not a legal conclusion.
>
> Several requirements — physical dimensions, placement on the principal display
> panel, printed colour contrast — cannot be reliably determined from an image and
> are deliberately referred for field verification rather than asserted as violations.
>
> No finding constitutes a legal determination of non-compliance. **The Legal
> Metrology Act, 2009 and the Rules made under it, as published in the Gazette of
> India, prevail in case of any discrepancy.**
>
> All demonstration data is synthetic. The products, manufacturers and listings shown
> are computer-generated and represent no real entity.

---

## 18. Future roadmap

**Near term**

- Managed PostgreSQL + object storage for durable multi-user deployment
- Barcode/QR extraction to link packs to a product master
- Batch mode for bulk marketplace audits
- Expanded Indian-language OCR

**Medium term**

- Fine-tuned layout model to detect the principal display panel geometrically
- Reference-object calibration (place a coin or card in frame for automatic mm/px)
- Officer mobile PWA with offline capture and deferred sync
- Rule versioning with effective-date ranges so historical inspections are evaluated
  against the law as it stood

**Longer term**

- Integration with enforcement case management
- Manufacturer compliance scorecards and risk-based inspection targeting
- Marketplace API integrations for continuous listing monitoring
- Multi-jurisdiction rule packs beyond LMPC 2011

---

<div align="center">

**MetriGuard AI** — built for the Legal Metrology compliance challenge.

*AI reads the package. The rule engine checks it. Evidence explains the finding.
The inspector decides.*

</div>
