"""Field benchmark: run the live pipeline over real market photographs.

For every dataset photograph the full inspection pipeline runs exactly as it
does for an inspector's upload. The outcome is compared with the crowd-sourced
ground truth to answer the questions a regulator would actually ask:

* Can the system read real packaging? (text plausibility, brand recall)
* Does it extract the right statutory values? (net-quantity accuracy)
* Does it refuse to accuse when it cannot see? (reliability-gate behaviour)
* Which panel did the photo show, and so which declarations *could* be seen?

Results are cached per engine in ``data/benchmark/<engine>.json`` keyed by the
image's content hash, so the benchmark is incremental and the UI loads it
instantly.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import pandas as pd

from ..core.config import DATA_DIR, get_settings
from ..core.enums import DeclarationField as DF, ImageCategory
from .off_dataset import (
    DatasetItem, brand_found, classify_panel, parse_quantity, quantity_matches,
)

logger = logging.getLogger(__name__)

BENCHMARK_DIR = DATA_DIR / "benchmark"

#: Declarations counted as "statutory declarations found".
STATUTORY_FIELDS = (
    DF.MANUFACTURER_NAME, DF.PACKER_NAME, DF.IMPORTER_NAME, DF.NET_QUANTITY,
    DF.RETAIL_SALE_PRICE, DF.MANUFACTURE_DATE, DF.PACKING_DATE, DF.BEST_BEFORE,
    DF.CONSUMER_CARE, DF.COUNTRY_OF_ORIGIN,
)


@dataclass
class BenchmarkRow:
    item_id: str
    barcode: str
    panel: str
    product: str
    brand: str
    engine: str
    image_sha: str
    width: int = 0
    height: int = 0
    ms: int = 0
    text_regions: int = 0
    plausibility: float = 0.0
    gate_tripped: bool = False
    verdict: str = ""
    score: float = 0.0
    findings: int = 0
    failures: int = 0
    panel_type: str = ""
    declarations_found: int = 0
    netq_truth: str = ""
    netq_extracted: str = ""
    netq_match: bool | None = None
    brand_read: bool | None = None
    mrp: str = ""
    manufacturer: str = ""
    corrections: int = 0
    ocr_excerpt: str = ""
    error: str = ""


def _cache_path(engine_key: str) -> Path:
    return BENCHMARK_DIR / f"{engine_key}.json"


def load_results(engine_key: str) -> dict[str, dict]:
    path = _cache_path(engine_key)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_results(engine_key: str, results: dict[str, dict]) -> None:
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _cache_path(engine_key).with_suffix(".tmp")
    tmp.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_cache_path(engine_key))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def evaluate_item(item: DatasetItem, engine, engine_key: str) -> BenchmarkRow:
    """Run the live pipeline on one dataset photograph."""
    from ..pipeline import UploadedImage, run_inspection

    data = item.image_path.read_bytes()
    row = BenchmarkRow(
        item_id=item.item_id, barcode=item.barcode, panel=item.panel,
        product=item.product_name, brand=item.brand, engine=engine_key,
        image_sha=_sha(data), netq_truth=item.net_quantity,
    )
    category = ImageCategory.FRONT if item.panel == "front" else ImageCategory.BACK
    started = time.perf_counter()
    try:
        outcome = run_inspection(
            [UploadedImage(filename=item.filename, data=data, category=category)],
            ocr_engine=engine,
        )
    except Exception as exc:  # one bad photo must not stop the benchmark
        logger.exception("Benchmark failed on %s", item.item_id)
        row.error = str(exc)[:300]
        return row
    row.ms = int((time.perf_counter() - started) * 1000)

    if not outcome.pages:
        row.error = "; ".join(outcome.warnings)[:300] or "image could not be processed"
        return row

    page = outcome.pages[0]
    text = page.ocr.full_text
    ext = outcome.extraction
    row.width, row.height = int(page.original.shape[1]), int(page.original.shape[0])
    row.text_regions = len(page.ocr.boxes)
    row.plausibility = round(page.ocr.plausibility, 3)
    row.gate_tripped = outcome.reliability_gate_tripped
    row.verdict = outcome.verdict.value
    row.score = outcome.score.overall
    row.findings = len(outcome.engine_result.findings)
    row.failures = len(outcome.engine_result.failures)
    row.panel_type = classify_panel(text, page.ocr.plausibility)
    row.declarations_found = sum(1 for f in STATUTORY_FIELDS if ext.value_of(f).strip())
    row.netq_extracted = ext.value_of(DF.NET_QUANTITY)
    row.netq_match = quantity_matches(row.netq_extracted, item.net_quantity)
    row.brand_read = brand_found(text, item.brand)
    row.mrp = ext.value_of(DF.RETAIL_SALE_PRICE)
    row.manufacturer = (
        ext.value_of(DF.MANUFACTURER_NAME) or ext.value_of(DF.PACKER_NAME)
    )[:80]
    row.corrections = len(outcome.ocr_corrections)
    row.ocr_excerpt = text[:400]
    return row


def run_benchmark(
    items: list[DatasetItem],
    engine,
    engine_key: str,
    *,
    force: bool = False,
    limit: int | None = None,
    progress: Callable[[int, int, DatasetItem], None] | None = None,
) -> pd.DataFrame:
    """Benchmark ``items`` incrementally; returns the full result table."""
    results = load_results(engine_key)
    todo = items if limit is None else items[:limit]
    dirty = 0
    for index, item in enumerate(todo, start=1):
        if progress:
            progress(index, len(todo), item)
        try:
            sha = _sha(item.image_path.read_bytes())
        except OSError:
            continue
        cached = results.get(item.item_id)
        if cached and cached.get("image_sha") == sha and not force:
            continue
        results[item.item_id] = asdict(evaluate_item(item, engine, engine_key))
        dirty += 1
        if dirty % 10 == 0:
            _save_results(engine_key, results)
    if dirty:
        _save_results(engine_key, results)
    return results_frame(engine_key, items)


def results_frame(engine_key: str, items: list[DatasetItem] | None = None) -> pd.DataFrame:
    """Cached results as a DataFrame (restricted to ``items`` when given)."""
    results = load_results(engine_key)
    if items is not None:
        wanted = {i.item_id for i in items}
        results = {k: v for k, v in results.items() if k in wanted}
    df = pd.DataFrame(list(results.values()))
    return df


def summarise(df: pd.DataFrame) -> dict:
    """Headline metrics for one engine's benchmark table."""
    if df.empty:
        return {}
    ok = df[df["error"].fillna("") == ""]
    netq = ok["netq_match"].dropna()
    brand = ok["brand_read"].dropna()
    readable = ok[~ok["gate_tripped"].astype(bool)]
    return {
        "images": int(len(df)),
        "processed": int(len(ok)),
        "readable_pct": round(100.0 * len(readable) / max(1, len(ok)), 1),
        "plausibility": round(100.0 * float(ok["plausibility"].mean() or 0), 1),
        "brand_recall": round(100.0 * float(brand.mean()), 1) if len(brand) else None,
        "brand_n": int(len(brand)),
        "netq_accuracy": round(100.0 * float(netq.mean()), 1) if len(netq) else None,
        "netq_n": int(len(netq)),
        "decl_per_image": round(float(ok["declarations_found"].mean() or 0), 2),
        "gate_pct": round(100.0 * float(ok["gate_tripped"].astype(bool).mean()), 1),
        "ms": int(ok["ms"].median()) if len(ok) else 0,
        "corrections": int(ok["corrections"].sum()) if "corrections" in ok else 0,
    }


def default_engine_key() -> str:
    return get_settings().ocr_engine


def has_quantity(item: DatasetItem) -> bool:
    return parse_quantity(item.net_quantity) is not None
