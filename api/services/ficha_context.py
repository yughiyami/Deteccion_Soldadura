"""The part of the ficha that comes from the client's session, as a pure view.

Spec: `welding-inspection` — "Technical Report Generation".

`build_ficha` folds stored measurements into the four classic sections. This
module adds what a defensible visual-testing record also needs and what the
stored measurements cannot know:

* the thirteen minimum report contents of ISO 17637 clause 7 (letters a-m), each
  recorded or explicitly "No registrado";
* the viewing conditions of clause 4, with a precaution (never a block) when they
  fall outside the standard;
* the model indications, with the weld localisation class kept apart from them;
* the stain colour verdicts, labelled as uncalibrated;
* the pre-weld advisor result;
* the provenance of each inference (model, hashes, thresholds, version).

Clause numbers and limits come from the research report
(docs/investigacion_proyectos_similares.md), which read third-party hosted copies
of the standard. Check them against the purchased edition before citing them.

GOOD WELDING IS NOT EVIDENCE OF ACCEPTANCE
------------------------------------------
The "Good Welding" / "Good Weld" classes are shown only as "Cordón localizado". No
function here derives an approval from them; "no defect" is never inferred from a
class, only from the inspector's own verdict.

Pure: no I/O, no Jinja, no WeasyPrint.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, List, Mapping, Optional, Sequence, Tuple

import capture_conditions
from api.schemas.ficha import FichaContext
from api.schemas.inference import InferenceResponse
from api.services.provenance import COLOR_FILTER_STATUS
from api.storage.measurements import MeasurementRecord

NOT_RECORDED = "No registrado"

#: Values the UI shows for "nothing chosen"; they are not a recorded choice.
#: "Ninguna" is NOT one of them: it is an answer the inspector may give.
_UNSPECIFIED = {"no especificada", "no especificado", ""}

#: Model classes that localise the weld bead. Never an indication, never a pass.
LOCALISATION_CLASSES = frozenset({"good welding", "good weld"})
LOCALISATION_TERM = "Cordón localizado"

INDICATION_NOTE = (
    "Salida directa del modelo: indicaciones o discontinuidades; no se evaluó ningún "
    "criterio de aceptación. La localización del cordón no es evidencia de aceptación."
)

LIMITATIONS_NOTE = (
    "Registro basado en fotografías (inspección indirecta): no sustituye la inspección "
    "visual directa de ISO 17637 cuando el acceso a la junta lo permite. Si el resultado "
    "no es concluyente, debe complementarse con otro ensayo no destructivo superficial. "
    "Las clases del modelo son indicaciones, no defectos, hasta que un inspector las "
    "evalúe contra un criterio de aceptación."
)

COLOR_NOTE = (
    f"Filtro de color {COLOR_FILTER_STATUS}: evidencia de color únicamente; por sí solo no "
    "confirma ni descarta óxido o aceite. Los umbrales son provisionales."
)

_MODEL_TITLES = {"weld": "del cordón", "surface": "de superficie"}

_COLOR_LABELS = {"OXIDO": "Óxido", "ACEITE": "Aceite", "NO CONCLUYENTE": "No concluyente"}
_LOAD_LABELS = {"estatica": "Estática", "dinamica": "Dinámica", "estructural": "Estructural"}
_PREHEAT_LABELS = {
    "requerido": "Requerido",
    "no_requerido": "No requerido",
    "ambiente": "Temperatura ambiente",
    "sin_dato": "Sin dato",
}
_SEVERITY_LABELS = {"critico": "Crítico", "precaucion": "Precaución", "info": "Información"}
_SEVERITY_ORDER = {"critico": 0, "precaucion": 1, "info": 2}
_NO_MEASURE = "Sin dato disponible; consulte la ficha del fabricante"

_ZONE_ROWS = ("Superior", "Centro", "Inferior")
_ZONE_COLS = ("izquierda", "centro", "derecha")


# --- view objects ----------------------------------------------------------------------


@dataclass(frozen=True)
class IsoRow:
    letter: str
    label: str
    value: str
    recorded: bool


@dataclass(frozen=True)
class Line:
    label: str
    value: str


@dataclass(frozen=True)
class IndicationRow:
    number: int
    model_class: str
    term: str
    confidence_pct: float
    zone: str
    detail: str
    is_localisation: bool


@dataclass(frozen=True)
class IndicationGroup:
    title: str
    note: str
    rows: List[IndicationRow]
    #: Detections that are indications (everything except the weld localisation).
    indications: int
    localised: bool


@dataclass(frozen=True)
class ColorRow:
    number: int
    model_class: str
    verdict: str
    agreement: str
    cause: Optional[str]
    caveat: Optional[str]
    rust_fraction: Optional[str]


@dataclass(frozen=True)
class ProvenanceGroup:
    title: str
    lines: List[Line]


@dataclass(frozen=True)
class AdvisorWarning:
    severity: str
    text: str


@dataclass(frozen=True)
class AdvisorView:
    lines: List[Line]
    requires_qualified_wps: bool
    warnings: List[AdvisorWarning]
    #: Cleaning, storage and fume advice, most severe first.
    process_advice: List[AdvisorWarning]
    disclaimer: str
    edition_caveat: Optional[str]


@dataclass(frozen=True)
class FichaContextView:
    iso_rows: List[IsoRow]
    iso_recorded: int
    iso_total: int
    capture_lines: List[Line]
    capture_notice: Optional[str]
    indication_groups: List[IndicationGroup]
    color_rows: List[ColorRow]
    color_note: str
    provenance_groups: List[ProvenanceGroup]
    advisor: Optional[AdvisorView]
    #: The inspector's own confirmed dictamen, shown apart from the module verdict.
    inspector_verdict: Optional[str] = None
    limitations: str = LIMITATIONS_NOTE

    def to_payload(self) -> dict:
        """The slice of the view worth persisting with the ficha record."""
        return {
            "iso17637": [
                {"letter": r.letter, "label": r.label, "value": r.value, "recorded": r.recorded}
                for r in self.iso_rows
            ],
            "iso17637_recorded": self.iso_recorded,
            "capture_notice": self.capture_notice,
            "provenance": [
                {"title": g.title, "lines": {line.label: line.value for line in g.lines}}
                for g in self.provenance_groups
            ],
        }


# --- small helpers ---------------------------------------------------------------------


def _g(value: float) -> str:
    return f"{value:g}"


def _text(value: Optional[str]) -> Optional[str]:
    """A recorded text, or ``None`` for blank and "nothing chosen" placeholders."""
    if value is None:
        return None
    cleaned = value.strip()
    return None if cleaned.casefold() in _UNSPECIFIED else cleaned


def _or_missing(value: Optional[str]) -> str:
    return _text(value) or NOT_RECORDED


def zone_label(bbox: Sequence[float], width: float, height: float) -> str:
    """Where a box sits on a 3x3 grid of the image (the operator's wording)."""
    x1, y1, x2, y2 = bbox

    def cell(low: float, high: float, size: float) -> int:
        if size <= 0:
            return 1
        return min(2, max(0, int(((low + high) / 2) / size * 3)))

    row, col = cell(y1, y2, height), cell(x1, x2, width)
    return "Centro" if (row, col) == (1, 1) else f"{_ZONE_ROWS[row]} {_ZONE_COLS[col]}"


def _is_localisation(class_name: str) -> bool:
    return class_name.strip().casefold() in LOCALISATION_CLASSES


def _measure_text(measure: Any) -> str:
    """A measure as text; a null measure gives its reason, never a blank."""

    def bound(value: Any) -> Optional[float]:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value) if math.isfinite(value) else None

    low, high = bound(measure.minimum), bound(measure.maximum)
    if low is None and high is None:
        return measure.reason or _NO_MEASURE
    unit = f" {measure.unit}" if measure.unit else ""
    if measure.typical:
        return f"aprox. {_g(low if low is not None else high)}{unit}"
    if low is not None and high is not None:
        return f"{_g(low)}{unit}" if low == high else f"{_g(low)} – {_g(high)}{unit}"
    if low is not None:
        return f"≥ {_g(low)}{unit}"
    return f"≤ {_g(high)}{unit}"


def _measure_missing(measure: Any) -> bool:
    return measure.minimum is None and measure.maximum is None


# --- ISO 17637 clause 7 ----------------------------------------------------------------


def _indication_summaries(inferences: Sequence[InferenceResponse]) -> List[str]:
    items: List[str] = []
    for run in inferences:
        for detection in run.detections:
            if _is_localisation(detection.class_name):
                continue
            zone = zone_label(detection.bbox, run.image_width, run.image_height)
            items.append(f"{detection.class_name} ({detection.confidence * 100:.0f} %) — {zone}")
    return items


def _criterion_row(inspection) -> Tuple[str, bool]:
    standard, level = _text(inspection.acceptance_standard), _text(inspection.quality_level)
    if standard and level:
        declared = f"{standard}, nivel {level}"
    elif standard:
        declared = f"{standard} (nivel de calidad no registrado)"
    elif level:
        declared = f"Nivel {level} (norma no registrada)"
    else:
        declared = NOT_RECORDED
    note = "Umbrales evaluados por los módulos A y B: AWS D1.1 (ver referencias por fila)."
    if (standard or level) and "aws d1.1" not in (standard or "").casefold():
        note += " La conformidad con el criterio declarado no se evalúa."
    return f"{declared}. {note}", bool(standard or level)


def _iso_rows(
    context: FichaContext,
    *,
    joint_id: str,
    measurements: Sequence[MeasurementRecord],
    overall_verdict: str,
) -> List[IsoRow]:
    data = context.inspection
    runs = context.inferences

    identity = [f"Junta {joint_id}"]
    for label, value in (
        ("componente", data.component_id),
        ("n.º de junta", data.joint_number),
        ("proyecto / OT", data.project_order),
    ):
        if _text(value):
            identity.append(f"{label}: {_text(value)}")

    thickness = _g(data.thickness_mm) + " mm" if data.thickness_mm is not None else None

    criterion, criterion_recorded = _criterion_row(data)

    imperfections: List[str] = []
    for record in measurements:
        imperfections.extend(f"Regla del módulo: {rule}" for rule in record.fired_rules)
    indications = _indication_summaries(runs)
    if indications:
        imperfections.append(
            "Indicaciones del modelo (no evaluadas contra criterio de aceptación): "
            + "; ".join(indications)
        )
    if _text(data.imperfection_location):
        imperfections.append(f"Ubicación declarada: {_text(data.imperfection_location)}")

    devices: List[str] = []
    if _text(data.test_devices):
        devices.append(_text(data.test_devices))
    for run in runs:
        record = run.provenance
        name = (record.model_name if record else None) or run.model
        devices.append(f"Detección asistida por modelo: {name} ({run.backend})")

    verdict = _text(data.inspector_verdict)
    result = [f"Dictamen del inspector: {verdict or NOT_RECORDED}"]
    if _text(data.inspector_observations):
        result.append(f"Observaciones: {_text(data.inspector_observations)}")
    if overall_verdict and overall_verdict != "—":
        result.append(f"Veredicto automático de los módulos: {overall_verdict}")

    name, date = _text(data.inspector_name), _text(data.inspection_date)

    def row(letter: str, label: str, value: Optional[str], recorded: Optional[bool] = None) -> IsoRow:
        return IsoRow(
            letter=letter,
            label=label,
            value=value or NOT_RECORDED,
            recorded=bool(value) if recorded is None else recorded,
        )

    return [
        row("a", "Fabricante del componente", _text(data.component_manufacturer)),
        row("b", "Organismo de ensayo, si es distinto", _text(data.testing_body)),
        row("c", "Identificación del objeto ensayado", "; ".join(identity)),
        row("d", "Material", _text(data.base_material)),
        row("e", "Tipo de unión", _text(data.joint_type)),
        row("f", "Espesor del material", thickness),
        row("g", "Proceso de soldeo", _text(data.welding_process)),
        row("h", "Criterios de aceptación", criterion, criterion_recorded),
        row(
            "i",
            "Imperfecciones que exceden los criterios y su ubicación",
            "\n".join(imperfections) or None,
        ),
        row("j", "Alcance del ensayo con referencia a planos", _text(data.extent_of_testing)),
        row("k", "Equipos o dispositivos de ensayo utilizados", "\n".join(devices) or None),
        row(
            "l",
            "Resultado del ensayo con referencia a los criterios de aceptación",
            "\n".join(result),
            bool(verdict),
        ),
        row(
            "m",
            "Nombre del inspector y fecha del ensayo",
            f"Inspector: {name or NOT_RECORDED}; fecha del ensayo: {date or NOT_RECORDED}",
            bool(name and date),
        ),
    ]


# --- viewing conditions (clause 4) -------------------------------------------------------


def _capture(context: FichaContext) -> Tuple[List[Line], Optional[str]]:
    conditions = context.capture_conditions

    def show(value: Optional[float], unit: str) -> str:
        return f"{_g(value)}{unit}" if value is not None else NOT_RECORDED

    lines = [
        Line("Iluminancia en la superficie", show(conditions.illuminance_lx, " lx")),
        Line("Distancia de observación", show(conditions.viewing_distance_mm, " mm")),
        Line("Ángulo de observación", show(conditions.viewing_angle_deg, "°")),
    ]
    deviations = capture_conditions.evaluate(
        conditions.illuminance_lx, conditions.viewing_distance_mm, conditions.viewing_angle_deg
    )
    return lines, capture_conditions.out_of_standard_statement(deviations)


# --- model output -----------------------------------------------------------------------------


def _indication_groups(inferences: Sequence[InferenceResponse]) -> List[IndicationGroup]:
    groups: List[IndicationGroup] = []
    for run in inferences:
        rows: List[IndicationRow] = []
        for number, detection in enumerate(run.detections, start=1):
            localisation = _is_localisation(detection.class_name)
            rows.append(
                IndicationRow(
                    number=number,
                    model_class=detection.class_name,
                    term=LOCALISATION_TERM if localisation else detection.class_name,
                    confidence_pct=round(detection.confidence * 100, 1),
                    zone=zone_label(detection.bbox, run.image_width, run.image_height),
                    detail=(
                        "Localización del cordón; no es evidencia de aceptación"
                        if localisation
                        else "Indicación sin evaluar contra un criterio de aceptación"
                    ),
                    is_localisation=localisation,
                )
            )
        groups.append(
            IndicationGroup(
                title=f"Indicaciones del modelo {_MODEL_TITLES.get(run.model, run.model)}",
                note=INDICATION_NOTE,
                rows=rows,
                indications=sum(1 for r in rows if not r.is_localisation),
                localised=any(r.is_localisation for r in rows),
            )
        )
    return groups


def _color_rows(inferences: Sequence[InferenceResponse]) -> List[ColorRow]:
    rows: List[ColorRow] = []
    for run in inferences:
        for number, detection in enumerate(run.detections, start=1):
            analysis = detection.color_analysis
            if analysis is None:
                continue
            fraction = analysis.metrics.rust_fraction
            rows.append(
                ColorRow(
                    number=number,
                    model_class=detection.class_name,
                    verdict=_COLOR_LABELS.get(analysis.verdict, analysis.verdict),
                    agreement=analysis.agreement,
                    cause=analysis.cause,
                    caveat=analysis.caveat,
                    rust_fraction=None if fraction is None else f"{fraction * 100:.1f} %",
                )
            )
    return rows


def _provenance_groups(inferences: Sequence[InferenceResponse]) -> List[ProvenanceGroup]:
    groups: List[ProvenanceGroup] = []
    for run in inferences:
        record = run.provenance

        def shown(value: Any) -> str:
            return NOT_RECORDED if value is None else str(value)

        lines = [
            Line("Modelo", shown(record.model_name if record else None)),
            Line("Motor de inferencia", run.backend),
            Line("SHA-256 del modelo", shown(record.model_sha256 if record else None)),
            Line(
                "Umbral de confianza",
                shown(_g(record.confidence_threshold) if record and record.confidence_threshold is not None else None),
            ),
            Line(
                "Umbral IoU (NMS)",
                shown(_g(record.iou_threshold) if record and record.iou_threshold is not None else None),
            ),
            Line("SHA-256 de la imagen", shown(record.image_sha256 if record else None)),
            Line("Versión de la aplicación", shown(record.app_version if record else None)),
        ]
        if record and record.git_commit:
            lines.append(Line("Commit", record.git_commit))
        if record and record.colour_filter_status:
            lines.append(Line("Filtro de color", record.colour_filter_status))
        groups.append(
            ProvenanceGroup(
                title=f"Modelo {_MODEL_TITLES.get(run.model, run.model)}",
                lines=lines,
            )
        )
    return groups


# --- advisor ---------------------------------------------------------------------------------------


def _advice(items: Sequence[Any]) -> List[AdvisorWarning]:
    ordered = sorted(items, key=lambda item: _SEVERITY_ORDER.get(item.severity, 99))
    return [
        AdvisorWarning(_SEVERITY_LABELS.get(item.severity, item.severity), item.text)
        for item in ordered
    ]


def _advisor_view(context: FichaContext) -> Optional[AdvisorView]:
    result = context.advisor
    if result is None:
        return None
    primary = result.primary
    parameters = primary.parameters
    preheat = primary.preheat

    preheat_text = _PREHEAT_LABELS.get(preheat.status, preheat.status)
    if not _measure_missing(preheat.minimum_c):
        preheat_text += f" · {_measure_text(preheat.minimum_c)}"

    temperature = (
        f"{_g(result.base_metal_temp_c)} °C" if result.base_metal_temp_c is not None else "No registrada"
    )
    lines = [
        Line("Material base", result.material_label),
        Line("Tipo de carga", _LOAD_LABELS.get(result.load, result.load)),
        Line("Espesor de la pieza más gruesa", f"{_g(result.thickness_mm)} mm"),
        Line("Temperatura del metal base", temperature),
        Line("Servicio a baja temperatura", "Sí" if result.low_temperature_service else "No"),
        Line("Pieza galvanizada", "Sí" if result.galvanized else "No"),
        Line(
            "Contaminante declarado",
            _COLOR_LABELS.get(result.contaminant, "Ninguno") if result.contaminant else "Ninguno",
        ),
        Line("Consumible principal", f"{primary.designation} ({primary.process})"),
        Line("Diámetro", _measure_text(parameters.diameter_mm)),
        Line("Corriente", _measure_text(parameters.amperage_a)),
        Line("Tensión", _measure_text(parameters.voltage_v)),
        Line("Precalentamiento", preheat_text),
        Line("Temperatura máxima entre pasadas", _measure_text(preheat.interpass_max_c)),
    ]
    return AdvisorView(
        lines=lines,
        requires_qualified_wps=result.requires_qualified_wps,
        warnings=_advice(result.warnings),
        process_advice=_advice(result.process_advice),
        disclaimer=result.disclaimer,
        edition_caveat=result.edition_caveat,
    )


# --- public ---------------------------------------------------------------------------------------


def build_context_view(
    context: FichaContext,
    *,
    joint_id: str,
    measurements: Sequence[MeasurementRecord],
    overall_verdict: str,
) -> FichaContextView:
    iso_rows = _iso_rows(
        context, joint_id=joint_id, measurements=measurements, overall_verdict=overall_verdict
    )
    capture_lines, capture_notice = _capture(context)
    return FichaContextView(
        iso_rows=iso_rows,
        iso_recorded=sum(1 for row in iso_rows if row.recorded),
        iso_total=len(iso_rows),
        capture_lines=capture_lines,
        capture_notice=capture_notice,
        indication_groups=_indication_groups(context.inferences),
        color_rows=_color_rows(context.inferences),
        color_note=COLOR_NOTE,
        provenance_groups=_provenance_groups(context.inferences),
        advisor=_advisor_view(context),
        inspector_verdict=_text(context.inspection.inspector_verdict),
    )


__all__ = [
    "COLOR_NOTE",
    "INDICATION_NOTE",
    "LIMITATIONS_NOTE",
    "LOCALISATION_TERM",
    "NOT_RECORDED",
    "AdvisorView",
    "ColorRow",
    "FichaContextView",
    "IndicationGroup",
    "IndicationRow",
    "IsoRow",
    "Line",
    "ProvenanceGroup",
    "build_context_view",
    "zone_label",
]
