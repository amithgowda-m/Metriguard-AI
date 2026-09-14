"""Synthetic demonstration label generator.

Every image produced here is **synthetic demo data**. Each carries a visible
"SYNTHETIC DEMO LABEL" watermark so a demonstration can never be mistaken for a
real enforcement record.

Images are rendered at runtime rather than committed as binaries, which keeps
the repository small and lets the live demo prove the pipeline is genuinely
running OCR rather than replaying cached results.
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass, field
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from ..core.enums import ImageCategory

WATERMARK = "SYNTHETIC DEMO LABEL - NOT A REAL PRODUCT"

#: Preferred system fonts, tried in order before the bundled fallback.
_FONT_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "C:\\Windows\\Fonts\\arial.ttf",
)
_BOLD_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:\\Windows\\Fonts\\arialbd.ttf",
)


@lru_cache(maxsize=64)
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Resolve a scalable font, falling back to Pillow's bundled default.

    Streamlit Cloud containers do not ship Arial/Helvetica, so the bundled
    fallback is what actually runs in the deployed demo.
    """
    for path in (_BOLD_CANDIDATES if bold else _FONT_CANDIDATES):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # pragma: no cover - very old Pillow
        return ImageFont.load_default()


@dataclass
class LabelSpec:
    """Declarative description of a label to render."""

    brand: str
    lines: list[tuple[str, int, bool]] = field(default_factory=list)
    header_color: tuple[int, int, int] = (28, 92, 74)
    background: tuple[int, int, int] = (252, 251, 247)
    text_color: tuple[int, int, int] = (24, 24, 28)
    width: int = 1000
    height: int = 720
    faded: bool = False
    tiny_block: list[str] = field(default_factory=list)


def render_label(spec: LabelSpec) -> bytes:
    """Render a label to PNG bytes."""
    img = Image.new("RGB", (spec.width, spec.height), spec.background)
    draw = ImageDraw.Draw(img)

    # Header band with the brand name.
    band_h = int(spec.height * 0.17)
    draw.rectangle([0, 0, spec.width, band_h], fill=spec.header_color)
    brand_font = _font(int(band_h * 0.42), bold=True)
    draw.text(
        (40, band_h // 2), spec.brand, font=brand_font,
        fill=(255, 255, 255), anchor="lm",
    )

    # Declaration block.
    y = band_h + 34
    for text, size, bold in spec.lines:
        colour = spec.text_color
        if spec.faded:
            # Deliberately poor contrast for the readability scenario.
            colour = tuple(min(255, c + 150) for c in spec.text_color)
        draw.text((44, y), text, font=_font(size, bold), fill=colour)
        y += size + 16

    # Very small print block - exercises the font-size pathway.
    if spec.tiny_block:
        y += 8
        for text in spec.tiny_block:
            draw.text((44, y), text, font=_font(11), fill=(120, 120, 128))
            y += 15

    # Watermark, bottom-right, unmistakably marking this as demo data.
    wm_font = _font(15, bold=True)
    draw.text(
        (spec.width - 30, spec.height - 22), WATERMARK, font=wm_font,
        fill=(198, 70, 70), anchor="rb",
    )

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def render_listing(
    title: str, rows: list[tuple[str, str]], price: str, mrp: str
) -> bytes:
    """Render a mock e-commerce product listing screenshot."""
    width, height = 1000, 760
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Browser chrome, so it reads visually as a web listing.
    draw.rectangle([0, 0, width, 56], fill=(242, 243, 245))
    for i, colour in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        draw.ellipse([22 + i * 22, 22, 34 + i * 22, 34], fill=colour)
    draw.rounded_rectangle([104, 14, width - 24, 42], 6, fill=(255, 255, 255))
    draw.text((116, 28), "https://demo-marketplace.example/product", font=_font(13),
              fill=(120, 124, 132), anchor="lm")

    draw.text((40, 96), title, font=_font(30, bold=True), fill=(28, 30, 36))

    draw.text((40, 152), price, font=_font(38, bold=True), fill=(178, 34, 34))
    draw.text((40 + len(price) * 22 + 26, 166), f"M.R.P.: {mrp}", font=_font(17),
              fill=(130, 134, 140))

    y = 236
    draw.text((40, y), "Product Details", font=_font(21, bold=True), fill=(28, 30, 36))
    y += 42
    for key, value in rows:
        draw.text((40, y), key, font=_font(16, bold=True), fill=(88, 92, 100))
        draw.text((330, y), value, font=_font(16), fill=(28, 30, 36))
        draw.line([40, y + 28, width - 40, y + 28], fill=(232, 234, 238))
        y += 46

    draw.text((width - 30, height - 22), WATERMARK, font=_font(15, bold=True),
              fill=(198, 70, 70), anchor="rb")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


# --------------------------------------------------------------------------- #
# The five demonstration scenarios
# --------------------------------------------------------------------------- #
@dataclass
class DemoScenario:
    key: str
    title: str
    description: str
    expected: str
    images: list[tuple[str, ImageCategory, bytes]] = field(default_factory=list)
    #: Physical package dimensions, where the scenario is meant to demonstrate
    #: the *calibrated* Rule 7 font-size path. Left None to demonstrate the
    #: honest "cannot determine physical size" deferral instead.
    calibration: dict | None = None


def _compliant_label() -> bytes:
    return render_label(LabelSpec(
        brand="NUTRIWAVE OATS",
        header_color=(28, 92, 74),
        lines=[
            ("Generic Name: Rolled Oats", 27, False),
            ("Net Quantity: 500 g", 31, True),
            ("Maximum Retail Price: Rs. 249.00", 31, True),
            ("(inclusive of all taxes)", 21, False),
            ("Unit Sale Price: Rs. 0.50 per g", 21, False),
            ("Manufactured by: NutriWave Foods Pvt Ltd", 24, False),
            ("Plot 14, MIDC Industrial Estate, Pune, Maharashtra 411019", 21, False),
            ("Mfg Date: 03/2026", 24, False),
            ("Best Before: 12 months from date of packaging", 22, False),
            ("Consumer Care: care@nutriwave.in | 1800-123-4567", 22, False),
            ("Country of Origin: India", 22, False),
        ],
    ))


def _missing_declarations_label() -> bytes:
    # No MRP, no consumer care, no manufacture date, no address PIN.
    return render_label(LabelSpec(
        brand="CRISPO SNACK MIX",
        header_color=(178, 78, 30),
        lines=[
            ("Generic Name: Extruded Snack Mix", 27, False),
            ("Net Quantity: 200 g", 31, True),
            ("Manufactured by: Crispo Foods", 24, False),
            ("Ingredients: Rice flour, corn, edible vegetable oil, spices, salt", 20, False),
            ("Nutrition Information per 100 g: Energy 512 kcal, Protein 6 g", 19, False),
            ("Store in a cool and dry place", 20, False),
        ],
    ))


def _readability_label() -> bytes:
    return render_label(LabelSpec(
        brand="PUREGLOW FACE CREAM",
        header_color=(120, 84, 148),
        faded=True,
        lines=[
            ("Generic Name: Moisturising Face Cream", 17, False),
            ("Net Quantity: 50 g", 16, False),
            ("MRP Rs. 399.00 (incl. of all taxes)", 16, False),
            ("Manufactured by: PureGlow Cosmetics Pvt Ltd", 14, False),
            ("Unit 7, Baddi Industrial Area, Himachal Pradesh 173205", 13, False),
        ],
        tiny_block=[
            "Mfg Date: 01/2026   Best Before: 24 months from manufacture",
            "Consumer Care: help@pureglow.in | 1800-222-3344",
            "For external use only. Keep away from direct sunlight.",
            "Country of Origin: India",
        ],
    ))


def _ecommerce_package_label() -> bytes:
    return render_label(LabelSpec(
        brand="AROMABEAN COFFEE",
        header_color=(74, 48, 32),
        lines=[
            ("Generic Name: Roasted & Ground Coffee", 27, False),
            ("Net Quantity: 250 g", 31, True),
            ("Maximum Retail Price: Rs. 549.00", 31, True),
            ("(inclusive of all taxes)", 21, False),
            ("Unit Sale Price: Rs. 2.20 per g", 21, False),
            ("Manufactured by: AromaBean Roasters Pvt Ltd", 24, False),
            ("Survey 88, Chikmagalur, Karnataka 577101", 21, False),
            ("Mfg Date: 02/2026", 24, False),
            ("Best Before: 09/2027", 24, False),
            ("Consumer Care: care@aromabean.in | 1800-555-9090", 22, False),
            ("Country of Origin: India", 22, False),
        ],
    ))


def _ecommerce_listing() -> bytes:
    # Listing shows a HIGHER price than the package MRP, and a different
    # quantity - the cross-source discrepancy the demo is meant to surface.
    return render_listing(
        title="AromaBean Roasted & Ground Coffee, Premium Arabica",
        rows=[
            ("Brand", "AromaBean"),
            ("Net Quantity", "200 g"),
            ("Item Form", "Ground"),
            ("Manufacturer", "AromaBean Roasters Private Limited"),
            ("Country of Origin", "India"),
            ("Consumer Care", "care@aromabean.in | 1800-555-9090"),
        ],
        price="Rs. 599.00",
        mrp="Rs. 549.00",
    )


def _imported_label() -> bytes:
    return render_label(LabelSpec(
        brand="ALPINE SWISS WAFERS",
        header_color=(38, 70, 132),
        lines=[
            ("Generic Name: Filled Wafer Biscuits", 27, False),
            ("Net Quantity: 300 g", 31, True),
            ("Maximum Retail Price: Rs. 899.00", 31, True),
            ("(inclusive of all taxes)", 21, False),
            ("Unit Sale Price: Rs. 3.00 per g", 21, False),
            ("Imported by: Continental Gourmet Imports Pvt Ltd", 24, False),
            ("Warehouse 22, Andheri East, Mumbai, Maharashtra 400059", 21, False),
            ("Country of Origin: Switzerland", 24, True),
            ("Mfg Date: 01/2026", 24, False),
            ("Best Before: 08/2027", 24, False),
            ("Consumer Care: support@cgimports.in | 1800-777-2020", 22, False),
        ],
    ))


def build_scenarios() -> list[DemoScenario]:
    """Build all five demonstration scenarios with freshly rendered images."""
    return [
        DemoScenario(
            key="DEMO_1_COMPLIANT",
            title="Demo 1 — Compliant packaged food",
            description=(
                "A rolled-oats pack carrying every mandatory declaration under "
                "Rule 6: generic name, net quantity, MRP inclusive of taxes, "
                "manufacturer name and full address, manufacture date, best-before, "
                "consumer care and country of origin."
            ),
            expected="COMPLIANT — no failed checks expected.",
            images=[("nutriwave_front.png", ImageCategory.FRONT, _compliant_label())],
            # A 180 mm x 240 mm carton front: PDP = 432 cm2, so Rule 7
            # Table-I requires at least 2.5 mm character height.
            calibration={
                "package_width_mm": 180.0, "shape": "RECTANGULAR",
                "width_cm": 18.0, "height_cm": 24.0,
            },
        ),
        DemoScenario(
            key="DEMO_2_MISSING",
            title="Demo 2 — Missing mandatory declarations",
            description=(
                "A snack pack with no retail sale price, no consumer care details "
                "and no month/year of manufacture. The manufacturer address is also "
                "incomplete."
            ),
            expected="NON-COMPLIANT — multiple CRITICAL/HIGH findings expected.",
            images=[("crispo_front.png", ImageCategory.FRONT, _missing_declarations_label())],
        ),
        DemoScenario(
            key="DEMO_3_READABILITY",
            title="Demo 3 — Readability and font size concern",
            description=(
                "A cosmetic pack where declarations are printed small and in low "
                "contrast. Demonstrates that the system reports a readability "
                "indicator and defers the statutory font-size question to field "
                "verification instead of asserting a violation."
            ),
            expected="REVIEW REQUIRED — readability/font findings, field verification.",
            images=[("pureglow_front.png", ImageCategory.FRONT, _readability_label())],
        ),
        DemoScenario(
            key="DEMO_4_ECOMMERCE",
            title="Demo 4 — Package vs e-commerce listing discrepancy",
            description=(
                "A coffee pack declaring ₹549.00 for 250 g, alongside a marketplace "
                "listing selling it at ₹599.00 and stating 200 g. Demonstrates "
                "cross-source comparison under Rule 6(10) and Rule 18(1)."
            ),
            expected="NON-COMPLIANT — price above declared MRP and quantity mismatch.",
            images=[
                ("aromabean_front.png", ImageCategory.FRONT, _ecommerce_package_label()),
                ("aromabean_listing.png", ImageCategory.ECOMMERCE_LISTING, _ecommerce_listing()),
            ],
        ),
        DemoScenario(
            key="DEMO_5_IMPORTED",
            title="Demo 5 — Imported commodity, conditional declarations",
            description=(
                "An imported wafer pack. Demonstrates the applicability engine "
                "switching on the importer (Rule 6(1)(a)) and country-of-origin "
                "(Rule 6(1)(aa)) rules that do not apply to domestic packages."
            ),
            expected="COMPLIANT — conditional import declarations satisfied.",
            images=[("alpine_front.png", ImageCategory.FRONT, _imported_label())],
            calibration={
                "package_width_mm": 200.0, "shape": "RECTANGULAR",
                "width_cm": 20.0, "height_cm": 26.0,
            },
        ),
    ]


@lru_cache(maxsize=1)
def cached_scenarios() -> tuple[DemoScenario, ...]:
    """Render each scenario once per process - images are deterministic."""
    return tuple(build_scenarios())


def get_scenario(key: str) -> DemoScenario | None:
    return next((s for s in cached_scenarios() if s.key == key), None)


def scenario_calibration(scenario: DemoScenario):
    """Build a pipeline ``Calibration`` from a scenario's declared dimensions."""
    from ..pipeline import Calibration
    from ..vision.font_analysis import PackageShape

    spec = scenario.calibration
    if not spec:
        return Calibration()
    return Calibration(
        enabled=True,
        package_width_mm=float(spec.get("package_width_mm", 0.0)),
        shape=PackageShape(spec.get("shape", "RECTANGULAR")),
        width_cm=float(spec.get("width_cm", 0.0)),
        height_cm=float(spec.get("height_cm", 0.0)),
        diameter_cm=float(spec.get("diameter_cm", 0.0)),
        total_surface_sqcm=float(spec.get("total_surface_sqcm", 0.0)),
        is_moulded=bool(spec.get("is_moulded", False)),
    )
