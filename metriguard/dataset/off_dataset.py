"""Loader for the Open Food Facts India label dataset.

The dataset is produced by the two import scripts in the repository root:

* ``import_json_front.py`` -> ``legal_metrology_dataset/annotations.json`` +
  ``images/`` (front / packaging photographs)
* ``import_json_back.py``  -> ``legal_metrology_dataset/back_annotations.json``
  + ``back_images/`` (back-of-pack photographs: ingredients, nutrition,
  declaration block)

Each record carries crowd-sourced ground truth (brand, net quantity, origin)
that lets the system be benchmarked on *real* Indian packaging rather than on
its own synthetic demo labels.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from ..interpretation.patterns import canonical_unit, normalize_number

ROOT = Path(__file__).resolve().parents[2]


def dataset_dir() -> Path:
    """Dataset root, overridable with the ``DATASET_DIR`` environment variable."""
    return Path(os.environ.get("DATASET_DIR", ROOT / "legal_metrology_dataset"))


@dataclass(frozen=True)
class DatasetItem:
    """One real product photograph with its crowd-sourced ground truth."""

    item_id: str            # barcode (+ panel suffix for uniqueness)
    barcode: str
    panel: str              # "front" or "back"
    image_path: Path
    product_name: str
    brand: str
    net_quantity: str
    manufacturing_places: str
    country_of_origin: str

    @property
    def title(self) -> str:
        name = self.product_name.strip() or "Unnamed product"
        return f"{name} ({self.brand.split(',')[0].strip()})" if self.brand else name

    @property
    def filename(self) -> str:
        return self.image_path.name


def _records(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def load_dataset(root: Path | None = None) -> list[DatasetItem]:
    """Every dataset record whose image exists on disk."""
    root = root or dataset_dir()
    items: list[DatasetItem] = []
    seen: set[str] = set()
    for panel, ann in (("front", "annotations.json"), ("back", "back_annotations.json")):
        for rec in _records(root / ann):
            rel = str(rec.get("image_path") or "")
            path = root / rel
            if not rel or not path.exists():
                continue
            barcode = str(rec.get("id") or path.stem)
            item_id = f"{panel}:{path.stem}"
            if item_id in seen:
                continue
            seen.add(item_id)
            items.append(
                DatasetItem(
                    item_id=item_id,
                    barcode=barcode,
                    panel=panel,
                    image_path=path,
                    product_name=str(rec.get("product_name") or "").strip(),
                    brand=str(rec.get("brand_or_manufacturer") or "").strip(),
                    net_quantity=str(rec.get("net_quantity") or "").strip(),
                    manufacturing_places=str(rec.get("manufacturing_places") or "").strip(),
                    country_of_origin=str(rec.get("country_of_origin") or "").strip(),
                )
            )
    return items


def dataset_summary(items: list[DatasetItem]) -> dict:
    return {
        "total": len(items),
        "front": sum(1 for i in items if i.panel == "front"),
        "back": sum(1 for i in items if i.panel == "back"),
        "brands": len({i.brand.split(",")[0].strip().lower() for i in items if i.brand}),
        "with_quantity": sum(1 for i in items if parse_quantity(i.net_quantity)),
    }


# --------------------------------------------------------------------------- #
# Ground-truth comparison helpers
# --------------------------------------------------------------------------- #
_QTY = re.compile(r"(?P<amount>\d+(?:[.,]\d+)?)\s*(?P<unit>[a-zA-Z]+)")

#: Conversion of canonical units onto a base unit for comparison.
_BASE = {"g": ("g", 1.0), "kg": ("g", 1000.0), "mg": ("g", 0.001),
         "ml": ("ml", 1.0), "l": ("ml", 1000.0), "n": ("n", 1.0)}


def parse_quantity(raw: str) -> tuple[float, str] | None:
    """``'52.5 g'`` -> ``(52.5, 'g')``; ``'1 kg'`` -> ``(1000.0, 'g')``."""
    if not raw:
        return None
    m = _QTY.search(raw.replace("×", "x"))
    if not m:
        return None
    unit = canonical_unit(m.group("unit"))
    amount = normalize_number(m.group("amount").replace(",", "."))
    if unit is None or amount is None or unit not in _BASE:
        return None
    base, factor = _BASE[unit]
    return round(amount * factor, 4), base


def quantity_matches(extracted: str, truth: str) -> bool | None:
    """True/False when both parse; None when the ground truth is unusable."""
    t = parse_quantity(truth)
    if t is None:
        return None
    e = parse_quantity(extracted)
    if e is None:
        return False
    return e[1] == t[1] and abs(e[0] - t[0]) <= max(0.5, 0.01 * t[0])


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def brand_found(ocr_text: str, brand: str) -> bool | None:
    """Was the (first listed) brand read anywhere on the photograph?"""
    first = brand.split(",")[0].strip()
    target = _norm(first)
    if len(target) < 3:
        return None
    haystack = _norm(ocr_text)
    if target in haystack:
        return True
    # Multi-word brands: accept when every significant word appears.
    words = [w for w in target.split() if len(w) >= 3]
    return bool(words) and all(w in haystack.split() for w in words)


# --------------------------------------------------------------------------- #
# Panel classification
# --------------------------------------------------------------------------- #
PANEL_DECLARATION = "Declaration block"
PANEL_NUTRITION = "Nutrition panel"
PANEL_INGREDIENTS = "Ingredients panel"
PANEL_FRONT = "Front / branding"
PANEL_UNREADABLE = "Unreadable"

_PANEL_CUES = {
    PANEL_DECLARATION: (
        r"m\.?r\.?p", r"retail\s*(?:sale\s*)?price", r"net\s*(?:wt|weight|qty|quantity|vol)",
        r"(?:mfd|mfg|manufactured|marketed|packed)\s*(?:by|on)", r"best\s*before",
        r"consumer\s*care|customer\s*care", r"use\s*by", r"inclusive\s*of\s*all\s*taxes",
        r"fssai|lic\.?\s*no",
    ),
    PANEL_NUTRITION: (
        r"nutrition", r"energy", r"protein", r"carbohydrate", r"\bfat\b", r"sodium",
        r"kcal", r"sugars?",
    ),
    PANEL_INGREDIENTS: (
        r"ingredients?", r"wheat|flour|maida", r"\bsalt\b", r"\boil\b", r"emulsifier",
        r"contains", r"permitted",
    ),
}


def classify_panel(ocr_text: str, plausibility: float) -> str:
    """Which part of the package a photograph mainly shows."""
    if plausibility < 0.45 or len(ocr_text.strip()) < 8:
        return PANEL_UNREADABLE
    low = ocr_text.lower()
    scores = {
        panel: sum(1 for cue in cues if re.search(cue, low))
        for panel, cues in _PANEL_CUES.items()
    }
    # Declaration cues are rarer and more decisive than nutrition/ingredient words.
    scores[PANEL_DECLARATION] *= 1.6
    best = max(scores, key=scores.get)
    return best if scores[best] >= 1.5 else PANEL_FRONT


def thumbnail(path: Path, width: int = 480, ratio: float = 0.75) -> bytes:
    """Centre-cropped JPEG thumbnail with a uniform aspect ratio (for galleries)."""
    import io

    from PIL import Image, ImageOps

    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        thumb = ImageOps.fit(img, (width, int(width * ratio)), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    thumb.save(buf, format="JPEG", quality=82)
    return buf.getvalue()
