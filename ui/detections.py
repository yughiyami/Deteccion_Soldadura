"""Presentation of YOLO detections: rows, KPIs, colour cards and drawn boxes.

Pure (Pillow only). The table is built from the API payload untouched: the YOLO
class always stays visible next to its technical term, and unknown classes are
shown verbatim.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

from ui import terminology as terms
from ui import theme

NO_VALUE = "—"

_ROW_NAMES = ("Superior", "Centro", "Inferior")
_COL_NAMES = ("izquierda", "centro", "derecha")


# -- summary and rows ------------------------------------------------------------


@dataclass(frozen=True)
class Summary:
    indications: int
    detections: int
    max_confidence: Optional[float]
    engine: str
    #: The model located the weld bead. Localisation only, never an acceptance.
    weld_located: bool = False


def _detections(payload: Optional[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    return list((payload or {}).get("detections") or [])


def summarize(payload: Mapping[str, Any]) -> Summary:
    items = _detections(payload)
    indications = [d for d in items if terms.is_indication(d["class_name"])]
    confidences = [d["confidence"] for d in indications]
    return Summary(
        indications=len(indications),
        detections=len(items),
        max_confidence=max(confidences) if confidences else None,
        engine=terms.engine_label(str(payload.get("backend", ""))),
        weld_located=any(terms.is_weld_location(d["class_name"]) for d in items),
    )


def _cell(low: float, high: float, size: float) -> int:
    middle = (low + high) / 2
    if size <= 0:
        return 1
    return min(2, max(0, int(middle / size * 3)))


def location_label(bbox: Sequence[float], width: float, height: float) -> str:
    x1, y1, x2, y2 = bbox
    row = _cell(y1, y2, height)
    col = _cell(x1, x2, width)
    zone = "Centro" if (row, col) == (1, 1) else f"{_ROW_NAMES[row]} {_COL_NAMES[col]}"
    return f"{zone} · x {round(x1)}–{round(x2)}, y {round(y1)}–{round(y2)} px"


def _color_text(detection: Mapping[str, Any]) -> str:
    analysis = detection.get("color_analysis")
    if not analysis:
        return NO_VALUE
    return f"{terms.color_verdict_label(analysis['verdict'])} · {analysis['agreement']}"


def build_rows(payload: Mapping[str, Any]) -> List[Dict[str, Any]]:
    width, height = payload.get("image_width", 0), payload.get("image_height", 0)
    rows = []
    for number, detection in enumerate(_detections(payload), start=1):
        entry = terms.describe(detection["class_name"])
        rows.append(
            {
                "#": number,
                "Indicación": entry.term,
                "Clase del modelo": detection["class_name"],
                "Ref. ISO 6520-1": entry.iso_display,
                "Confianza (%)": detection["confidence"] * 100,
                "Ubicación": location_label(detection["bbox"], width, height),
                "Color": _color_text(detection),
            }
        )
    return rows


# -- colour analysis ---------------------------------------------------------------

_METRIC_LABELS: Tuple[Tuple[str, str, str], ...] = (
    ("rust_fraction", "Fracción de óxido", "pct"),
    ("delta_l", "Δ luminosidad (L*)", "num"),
    ("delta_chroma", "Δ croma", "num"),
    ("median_chroma", "Croma mediano", "num"),
    ("hue_variance", "Varianza de matiz", "num"),
    ("valid_pixels", "Píxeles válidos", "int"),
    ("reference_available", "Referencia local del acero", "bool"),
)


def _metric_text(kind: str, value: Any) -> str:
    if kind == "pct":
        return f"{value * 100:.1f} %"
    if kind == "int":
        return str(int(value))
    if kind == "bool":
        return "Disponible" if value else "No disponible"
    return f"{value:.2f}"


def _metrics(raw: Mapping[str, Any]) -> List[Tuple[str, str]]:
    rows = []
    for key, label, kind in _METRIC_LABELS:
        value = raw.get(key)
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            continue
        rows.append((label, _metric_text(kind, value)))
    return rows


@dataclass(frozen=True)
class ColorCard:
    number: int
    yolo_class: str
    term: str
    confidence: float
    verdict: str
    agreement: str
    cause: Optional[str]
    caveat: Optional[str]
    metrics: List[Tuple[str, str]] = field(default_factory=list)

    @property
    def prominent(self) -> bool:
        return self.agreement == "CONTRADICHO"


def color_cards(payload: Mapping[str, Any]) -> List[ColorCard]:
    cards = []
    for number, detection in enumerate(_detections(payload), start=1):
        analysis = detection.get("color_analysis")
        if not analysis:
            continue
        cards.append(
            ColorCard(
                number=number,
                yolo_class=detection["class_name"],
                term=terms.describe(detection["class_name"]).term,
                confidence=detection["confidence"],
                verdict=terms.color_verdict_label(analysis["verdict"]),
                agreement=analysis["agreement"],
                cause=analysis.get("cause"),
                caveat=analysis.get("caveat"),
                metrics=_metrics(analysis.get("metrics") or {}),
            )
        )
    return cards


def suggest_contaminant(payload: Optional[Mapping[str, Any]]) -> Optional[str]:
    """The advisor contaminant implied by the colour filter, if unambiguous."""
    verdicts = {
        d["color_analysis"]["verdict"]
        for d in _detections(payload)
        if d.get("color_analysis")
        and d["color_analysis"]["verdict"] in {"OXIDO", "ACEITE"}
    }
    return verdicts.pop() if len(verdicts) == 1 else None


# -- drawn boxes ---------------------------------------------------------------------

#: The weld localisation is drawn in the neutral band colour, never in the OK
#: green: it says where the bead is, not that the bead is acceptable.
_BOX_COLORS = {
    terms.KIND_WELD_LOCATION: theme.BAND,
    terms.KIND_SURFACE: theme.ACCENT,
}
_DEFAULT_BOX = theme.WARN


def box_colour(class_name: str) -> str:
    return _BOX_COLORS.get(terms.describe(class_name).kind, _DEFAULT_BOX)


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1 has no scalable default
        return ImageFont.load_default()


def _rgb(hex_colour: str) -> Tuple[int, int, int]:
    value = hex_colour.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def annotate_image(image_bytes: bytes, detections: Sequence[Mapping[str, Any]]) -> Image.Image:
    """The photo with numbered, labelled boxes that read on dark and light scenes.

    Each box is a dark outline under a coloured one, and each label is a solid
    chip, so no box depends on the photo's own brightness.
    """
    with Image.open(io.BytesIO(image_bytes)) as source:
        image = source.convert("RGB")
    width, height = image.size
    draw = ImageDraw.Draw(image)
    thickness = max(2, min(width, height) // 220)
    font = _font(max(13, min(width, height) // 28))
    outline = _rgb(theme.BG)

    for number, detection in enumerate(detections, start=1):
        entry = terms.describe(detection["class_name"])
        colour = _rgb(box_colour(detection["class_name"]))
        x1, y1, x2, y2 = (float(v) for v in detection["bbox"])
        x1, x2 = sorted((min(max(x1, 0), width - 1), min(max(x2, 0), width - 1)))
        y1, y2 = sorted((min(max(y1, 0), height - 1), min(max(y2, 0), height - 1)))
        if x2 - x1 < 1 or y2 - y1 < 1:
            continue
        draw.rectangle([x1 - 1, y1 - 1, x2 + 1, y2 + 1], outline=outline, width=thickness + 2)
        draw.rectangle([x1, y1, x2, y2], outline=colour, width=thickness)

        label = f"{number} {entry.term} {detection['confidence'] * 100:.0f}%"
        left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
        pad = max(3, thickness + 1)
        chip_w, chip_h = right - left + 2 * pad, bottom - top + 2 * pad
        cx = min(max(x1, 0), max(width - chip_w, 0))
        cy = y1 - chip_h if y1 - chip_h >= 0 else min(y1, max(height - chip_h, 0))
        draw.rectangle([cx, cy, cx + chip_w, cy + chip_h], fill=colour)
        draw.text((cx + pad - left, cy + pad - top), label, fill=_rgb(theme.ON_ACCENT), font=font)
    return image


__all__ = [
    "ColorCard",
    "Summary",
    "annotate_image",
    "box_colour",
    "build_rows",
    "color_cards",
    "location_label",
    "suggest_contaminant",
    "summarize",
]
