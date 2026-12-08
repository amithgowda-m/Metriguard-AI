"""Training script for MetriGuard AI's custom self-made ML models.

Generates synthetic training datasets and trains:
1. ``char_ocr_mlp.joblib`` — Multi-Layer Perceptron (MLP) neural network for
   character recognition from segmented glyph patches.
2. ``field_retriever.joblib`` — TF-IDF + Logistic Regression classifier for
   retrieving statutory declaration fields and values from OCR text lines.

Usage:
    python -m metriguard.ml.train
"""

from __future__ import annotations

import json
import logging
import os
import random
from pathlib import Path

import cv2
import joblib
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline

from ..core.enums import DeclarationField as DF
from .char_features import CHAR_VOCAB, extract_batch_features
from .field_retriever import MODEL_PATH as FIELD_MODEL_PATH
from .field_retriever import NONE_LABEL
from .char_ocr import MODEL_PATH as CHAR_MODEL_PATH

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

_FONT_PATHS = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def _load_fonts(sizes: tuple[int, ...]) -> list[ImageFont.FreeTypeFont]:
    fonts: list[ImageFont.FreeTypeFont] = []
    for path in _FONT_PATHS:
        if os.path.exists(path):
            for sz in sizes:
                try:
                    fonts.append(ImageFont.truetype(path, sz))
                except OSError:
                    pass
    if not fonts:
        for sz in sizes:
            try:
                fonts.append(ImageFont.load_default(size=sz))
            except TypeError:
                fonts.append(ImageFont.load_default())
    return fonts


def _render_char_mask(
    ch: str,
    font: ImageFont.FreeTypeFont,
    rng: random.Random,
    augment: bool = True,
) -> np.ndarray | None:
    """Render a single character and return its tight binary foreground mask."""
    canvas_size = 96
    bg_val = rng.randint(215, 255) if augment else 255
    fg_val = rng.randint(0, 70) if augment else 0

    img = Image.new("L", (canvas_size, canvas_size), color=bg_val)
    draw = ImageDraw.Draw(img)
    draw.text((canvas_size // 2, canvas_size // 2), ch, font=font, fill=fg_val, anchor="mm")
    arr = np.array(img, dtype=np.uint8)

    if augment:
        # Random small rotation (-6 to +6 deg).
        if rng.random() < 0.65:
            angle = rng.uniform(-6.0, 6.0)
            m = cv2.getRotationMatrix2D((canvas_size / 2, canvas_size / 2), angle, 1.0)
            arr = cv2.warpAffine(
                arr, m, (canvas_size, canvas_size),
                borderValue=bg_val, flags=cv2.INTER_LINEAR,
            )
        # Random slight blur (simulating downscaling / camera softness).
        if rng.random() < 0.35:
            arr = cv2.GaussianBlur(arr, (3, 3), sigmaX=rng.uniform(0.3, 0.8))

    # Threshold using the same adaptive method as inference.
    mask = cv2.adaptiveThreshold(
        arr, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV, 31, 8,
    )

    if augment and rng.random() < 0.25:
        k = np.ones((2, 2), np.uint8)
        if rng.random() < 0.5:
            mask = cv2.dilate(mask, k, iterations=1)
        else:
            mask = cv2.erode(mask, k, iterations=1)

    ys, xs = np.where(mask > 0)
    if ys.size < 4 or xs.size < 2:
        return None
    return mask[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]


def train_char_ocr(save_path: Path = CHAR_MODEL_PATH) -> float:
    """Generate synthetic glyph dataset and train the custom MLP OCR model."""
    rng = random.Random(42)
    sizes = (12, 14, 17, 21, 25, 30, 36, 42)
    fonts = _load_fonts(sizes)
    logger.info("Loaded %d font/size variants for character OCR training.", len(fonts))

    masks: list[np.ndarray] = []
    labels: list[str] = []

    for ch in CHAR_VOCAB:
        # Clean + augmented samples across every font/size.
        for font in fonts:
            clean = _render_char_mask(ch, font, rng, augment=False)
            if clean is not None:
                masks.append(clean)
                labels.append(ch)
            for _ in range(8):
                aug = _render_char_mask(ch, font, rng, augment=True)
                if aug is not None:
                    masks.append(aug)
                    labels.append(ch)

    logger.info("Extracting features for %d glyph samples...", len(masks))
    X = extract_batch_features(masks)
    y = np.array(labels)

    X_train, X_val, y_train, y_val = train_test_split(
        X, y, test_size=0.12, stratify=y, random_state=42
    )

    clf = MLPClassifier(
        hidden_layer_sizes=(256, 128),
        activation="relu",
        solver="adam",
        alpha=1e-4,
        batch_size=256,
        learning_rate_init=1e-3,
        max_iter=45,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=6,
        random_state=42,
    )
    logger.info("Training custom MLP character classifier on %d samples...", len(X_train))
    clf.fit(X_train, y_train)

    val_acc = float(clf.score(X_val, y_val))
    logger.info("Custom Character OCR validation accuracy: %.2f%%", val_acc * 100.0)

    save_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"classifier": clf, "classes": clf.classes_}, save_path, compress=3)
    logger.info("Saved Character OCR model to %s (%.2f MB)", save_path, save_path.stat().st_size / 1e6)

    # Export a visual contact sheet of sample synthetic glyphs so they can be inspected on disk.
    _save_sample_glyph_grid(masks, labels)
    return val_acc


def _save_sample_glyph_grid(
    masks: list[np.ndarray],
    labels: list[str],
    out_dir: Path | None = None,
) -> Path:
    """Save a contact-sheet PNG of sample synthetic training glyphs."""
    root = Path(__file__).resolve().parents[2]
    target_dir = out_dir or (root / "data" / "synthetic_samples")
    target_dir.mkdir(parents=True, exist_ok=True)

    cell = 44
    cols = 16
    sample_indices = list(range(0, min(len(masks), 16 * 8 * 24), max(1, len(masks) // 128)))[:128]
    rows = max(1, (len(sample_indices) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * cell, rows * cell), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)

    for idx, m_idx in enumerate(sample_indices):
        r, c = divmod(idx, cols)
        x0, y0 = c * cell, r * cell
        glyph = masks[m_idx]
        gh, gw = glyph.shape[:2]
        scale = min(28.0 / max(1, gh), 28.0 / max(1, gw))
        nw, nh = max(1, int(gw * scale)), max(1, int(gh * scale))
        resized = cv2.resize(glyph, (nw, nh), interpolation=cv2.INTER_AREA)
        # Invert so ink is dark on white background for easy viewing.
        pil_g = Image.fromarray(255 - resized).convert("RGB")
        sheet.paste(pil_g, (x0 + (cell - nw) // 2, y0 + (cell - nh) // 2 - 4))
        draw.text((x0 + 3, y0 + cell - 12), labels[m_idx], fill=(120, 120, 120))
        draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(230, 230, 230))

    grid_path = target_dir / "synthetic_glyph_grid.png"
    sheet.save(grid_path)
    logger.info("Saved synthetic glyph sample grid to %s", grid_path)
    return grid_path


def _build_field_training_corpus() -> tuple[list[str], list[str]]:
    """Build a synthetic training corpus of Indian commodity label lines."""
    rng = random.Random(123)
    texts: list[str] = []
    labels: list[str] = []

    def add(label: str, samples: list[str]) -> None:
        for s in samples:
            texts.append(s)
            labels.append(label)
            # Add noisy OCR-like variant so the ML retriever generalizes
            # to imperfect character recognition (e.g. I/l, rt->n, ri->d).
            noisy = (
                s.replace("I", "l")
                .replace("rt", "n")
                .replace("ri", "d")
                .replace("ty", "w")
            )
            if noisy != s:
                texts.append(noisy)
                labels.append(label)

    brands = ["NutriWave", "Crispo", "PureGlow", "AromaBean", "Alpine Swiss", "FreshMart", "VedaHerb"]
    companies = [
        "NutriWave Foods Pvt Ltd", "AromaBean Roasters Pvt Ltd", "PureGlow Cosmetics Pvt Ltd",
        "Continental Gourmet Imports Pvt Ltd", "Crispo Snacks India LLP", "Himalaya Wellness Co",
        "Sunrise Agro Industries Ltd", "Metro Consumer Products Pvt Ltd",
    ]
    cities = [
        "Plot 14, MIDC Industrial Estate, Pune, Maharashtra 411019",
        "Survey 88, Chikmagalur, Karnataka 577101",
        "Unit 7, Baddi Industrial Area, Himachal Pradesh 173205",
        "Warehouse 22, Andheri East, Mumbai, Maharashtra 400059",
        "Sector 18, Gurugram, Haryana 122015",
        "12/B, Peenya Industrial Area, Bengaluru, Karnataka 560058",
    ]
    generics = [
        "Rolled Oats", "Extruded Snack Mix", "Moisturising Face Cream",
        "Roasted & Ground Coffee", "Filled Wafer Biscuits", "Instant Noodles",
        "Herbal Shampoo", "Dishwash Liquid Gel", "LED Desk Lamp",
    ]
    quantities = [
        "50 g", "100 g", "200 g", "250 g", "500 g", "1 kg",
        "250 ml", "500 ml", "1 L", "10 Units",
    ]

    # Enrich vocabulary with real product metadata from legal_metrology_dataset
    # (when present locally; images are not used here).
    dataset_dir = Path(__file__).resolve().parents[2] / "legal_metrology_dataset"
    for fname in ("annotations.json", "back_annotations.json"):
        fpath = dataset_dir / fname
        if not fpath.exists():
            continue
        try:
            records = json.loads(fpath.read_text(encoding="utf-8"))
            for rec in records:
                if pname := str(rec.get("product_name", "")).strip():
                    generics.append(pname)
                if bname := str(rec.get("brand_or_manufacturer", "")).strip():
                    brands.append(bname)
                    companies.append(bname)
                if qty := str(rec.get("net_quantity", "")).strip():
                    quantities.append(qty)
                if place := str(rec.get("manufacturing_places", "")).strip():
                    cities.append(place)
        except Exception as exc:
            logger.warning("Could not read %s: %s (Not Really Necessary)", fpath, exc)

    # Generate rich variations per field.
    for _ in range(140):
        price = f"{rng.randint(25, 1999)}.00"
        cur = rng.choice(["Rs.", "₹", "INR", "Rs"])
        prefix = rng.choice(["Maximum Retail Price:", "MRP:", "M.R.P.", "MRP", "Retail Sale Price:"])
        suffix = rng.choice(["", " (inclusive of all taxes)", " (incl. of all taxes)"])
        add(DF.RETAIL_SALE_PRICE.value, [f"{prefix} {cur} {price}{suffix}"])

        qty = rng.choice(quantities)
        qpref = rng.choice(["Net Quantity:", "Net Qty:", "Net Wt:", "Net Weight:", "Quantity:"])
        add(DF.NET_QUANTITY.value, [f"{qpref} {qty}"])

        usp = f"{rng.uniform(0.2, 15.0):.2f}"
        unit = rng.choice(["g", "ml", "kg", "unit"])
        add(DF.UNIT_SALE_PRICE.value, [f"Unit Sale Price: Rs. {usp} per {unit}"])

        comp = rng.choice(companies)
        mpref = rng.choice(["Manufactured by:", "Mfd by:", "Mfg by:", "Marketed by:"])
        add(DF.MANUFACTURER_NAME.value, [f"{mpref} {comp}"])
        add(DF.MANUFACTURER_ADDRESS.value, [rng.choice(cities)])
        add(DF.PACKER_NAME.value, [f"{rng.choice(['Packed by:', 'Pkd by:'])} {comp}"])
        add(DF.IMPORTER_NAME.value, [f"{rng.choice(['Imported by:', 'Imported & Marketed by:'])} {comp}"])

        mo = f"{rng.randint(1, 12):02d}"
        yr = rng.randint(2025, 2027)
        dpref = rng.choice(["Mfg Date:", "Date of Manufacture:", "Mfd:", "Manufactured on:"])
        add(DF.MANUFACTURE_DATE.value, [f"{dpref} {mo}/{yr}"])
        add(DF.PACKING_DATE.value, [f"{rng.choice(['Pkd Date:', 'Packed on:', 'Date of Packing:'])} {mo}/{yr}"])
        add(DF.IMPORT_DATE.value, [f"{rng.choice(['Date of Import:', 'Import Date:'])} {mo}/{yr}"])

        bb = rng.choice([
            f"Best Before: {rng.randint(6, 24)} months from date of packaging",
            f"Best Before: {mo}/{yr + 1}",
            f"Use By: {mo}/{yr + 1}",
            f"Expiry Date: {mo}/{yr + 1}",
        ])
        add(DF.BEST_BEFORE.value, [bb])

        b = rng.choice(brands).lower().replace(" ", "")
        phone = f"1800-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}"
        add(DF.CONSUMER_CARE.value, [
            f"{rng.choice(['Consumer Care:', 'Customer Care:', 'Helpline:'])} care@{b}.in | {phone}",
            f"For feedback contact: support@{b}.com, {phone}",
        ])

        country = rng.choice(["India", "Switzerland", "Germany", "Japan", "USA", "Italy", "Thailand"])
        add(DF.COUNTRY_OF_ORIGIN.value, [
            f"{rng.choice(['Country of Origin:', 'Made in', 'Origin:'])} {country}",
        ])

        add(DF.GENERIC_NAME.value, [f"{rng.choice(['Generic Name:', 'Commodity:', 'Product Name:'])} {rng.choice(generics)}"])
        add(DF.BRAND_NAME.value, [f"Brand: {rng.choice(brands)}", rng.choice(brands).upper()])

        add(NONE_LABEL, [
            "(inclusive of all taxes)",
            "SYNTHETIC DEMO LABEL - NOT A REAL PRODUCT",
            "Ingredients: Rice flour, corn, edible vegetable oil, spices, salt",
            "Nutrition Information per 100 g: Energy 512 kcal, Protein 6 g",
            "Store in a cool and dry place",
            "For external use only. Keep away from direct sunlight.",
            "Keep out of reach of children",
            "FSSAI Lic. No. 10012022000123",
            "Batch No: B2603A",
            "Item Form",
            "Product Details",
        ])

    return texts, labels


def train_field_retriever(save_path: Path = FIELD_MODEL_PATH) -> float:
    """Train the custom TF-IDF + LogisticRegression field & value retriever."""
    texts, labels = _build_field_training_corpus()
    X_train, X_val, y_train, y_val = train_test_split(
        texts, labels, test_size=0.2, stratify=labels, random_state=42
    )

    pipeline = Pipeline([
        (
            "tfidf",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(2, 5),
                max_features=15000,
                sublinear_tf=True,
            ),
        ),
        (
            "clf",
            LogisticRegression(
                max_iter=1000,
                C=5.0,
                random_state=42,
            ),
        ),
    ])
    logger.info("Training custom Field Retriever on %d label lines...", len(X_train))
    pipeline.fit(X_train, y_train)

    val_acc = float(pipeline.score(X_val, y_val))
    logger.info("Custom Field Retriever validation accuracy: %.2f%%", val_acc * 100.0)

    save_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, save_path, compress=3)
    logger.info("Saved Field Retriever model to %s (%.2f MB)", save_path, save_path.stat().st_size / 1e6)
    return val_acc


def main() -> None:
    char_acc = train_char_ocr()
    field_acc = train_field_retriever()
    logger.info(
        "Training complete. Char OCR acc: %.2f%% | Field Retriever acc: %.2f%%",
        char_acc * 100.0,
        field_acc * 100.0,
    )


if __name__ == "__main__":
    main()
