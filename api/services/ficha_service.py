"""Ficha assembly, HTML render and PDF conversion (Slice 4b).

Spec: `welding-inspection` — "Technical Report Generation"; `inspection-api` —
"Ficha Generation Endpoint".
Design: "PDF Fichas" and the ADR "PDF library" (WeasyPrint over ReportLab).

THREE STAGES, DELIBERATELY SEPARATE
-----------------------------------
``build_ficha``  measurement rows -> a pure value object (no I/O, no Jinja).
``render_html``  that value object -> HTML (Jinja2, autoescaping ON).
``render_pdf``   that HTML -> PDF bytes (WeasyPrint, native libs required).

The split is what makes the report testable on a Windows dev host: everything
that is OUR logic lives in the first two stages and is asserted in
`tests/unit/test_ficha_template.py` without importing WeasyPrint at all, so a
template regression can never hide behind a missing `libpango`. WeasyPrint is
imported lazily inside :func:`render_pdf` for the same reason — importing this
module must not require the native stack.

AUTOESCAPING IS NON-NEGOTIABLE
------------------------------
``cause`` and ``fired_rules`` are free text produced by the CV modules, and the
annotated-image filenames come off the filesystem. The Jinja environment is
built with ``autoescape=True`` and no ``|safe`` filter is used anywhere in
`ficha.html`; image ``src`` attributes are BARE FILENAMES resolved against a
`base_url` the server controls, never a URL concatenated from free text. This is
the injection/SSRF surface a Judgment Day round flagged as theoretical — the
rules above are what keep it theoretical.

SPANISH IS THE DOCUMENT LANGUAGE, ENGLISH IS THE CODE LANGUAGE
--------------------------------------------------------------
The four section names are fixed by the spec (Trazabilidad, Geometría,
Defectología, Dimensionalidad) and the verdict vocabulary is already Spanish
(APROBADO / RECHAZADO / NO MEDIBLE), so the rendered ficha an inspector signs is
Spanish. Identifiers, comments and docstrings stay English, as everywhere else
in this repository.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from jinja2 import Environment, FileSystemLoader

import capture_conditions
from api.schemas.ficha import FichaContext
from api.services import ficha_context
from api.settings import Settings
from api.storage import Database
from api.storage import fichas as fichas_store
from api.storage import measurements as measurements_store
from api.storage.ids import validate_id
from api.storage.measurements import (
    KIND_CONTAMINANT,
    KIND_VGROOVE,
    MeasurementRecord,
)
from modules.contaminant import rules as contaminant_rules
from modules.vgroove import rules as vgroove_rules
from modules.vgroove.calibration import MINIMUM_K_PX_MM

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
TEMPLATE_NAME = "ficha.html"

#: The file name the generated PDF gets inside `data/artifacts/<joint_id>/`.
PDF_FILENAME = "ficha.pdf"

#: Payload flag: the stored ficha carries data only the client could provide.
CLIENT_CONTEXT_KEY = "has_client_context"

#: Serialises "may I replace it?" with the write (the API runs one worker).
_STORE_LOCK = threading.Lock()

#: Image suffixes the ficha will embed. Anything else on the artifacts
#: directory is ignored rather than handed to the renderer — SVG in particular
#: is an active document format, not a picture.
ALLOWED_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg")

SECTION_TRAZABILIDAD = "Trazabilidad"
SECTION_GEOMETRIA = "Geometría"
SECTION_DEFECTOLOGIA = "Defectología"
SECTION_DIMENSIONALIDAD = "Dimensionalidad"

SECTION_ORDER = (
    SECTION_TRAZABILIDAD,
    SECTION_GEOMETRIA,
    SECTION_DEFECTOLOGIA,
    SECTION_DIMENSIONALIDAD,
)

#: Empty-value placeholder. One character, one meaning: nothing to show here.
NOT_APPLICABLE = "—"

VERDICT_APROBADO = "APROBADO"
VERDICT_RECHAZADO = "RECHAZADO"
VERDICT_NO_MEDIBLE = "NO MEDIBLE"

#: Worst-first ranking used to fold per-measurement verdicts into one.
_VERDICT_SEVERITY = {
    VERDICT_RECHAZADO: 3,
    VERDICT_NO_MEDIBLE: 2,
    VERDICT_APROBADO: 1,
}

KIND_LABELS = {
    KIND_CONTAMINANT: "Contaminación superficial (Módulo A)",
    KIND_VGROOVE: "Metrología de bisel en V (Módulo B)",
}

# --- AWS D1.1 references --------------------------------------------------
#
# HONEST SCOPE NOTE. Nothing in this repository carries AWS D1.1 CLAUSE NUMBERS:
# `fichas_config.py` only offers "AWS D1.1" as one entry in a norm dropdown, and
# the modules' rule strings name the standard, not a clause. Clause numbering
# also moves between editions (the fabrication clauses were renumbered in the
# 2020 edition), so inventing "§5.15" here would put a number an inspector might
# cite into a signed document on no authority whatsoever.
#
# So each reference names the standard and the REQUIREMENT AREA the threshold
# comes from, and the ficha footer says which edition/clause fields still need a
# welding engineer's sign-off. Filling exact clause numbers is a one-line change
# per entry in this table once that authority exists.
REFERENCE_CLEANLINESS = (
    "AWS D1.1 — Fabricación: limpieza de metal base y de la junta"
)
REFERENCE_GROOVE_ANGLE = (
    "AWS D1.1 — Fabricación: preparación de bisel, tolerancia de ángulo incluido"
)
REFERENCE_ROOT_OPENING = (
    "AWS D1.1 — Fabricación: armado de junta, tolerancia de abertura de raíz"
)
REFERENCE_MEASUREMENT = (
    "AWS D1.1 — Inspección: tolerancia dimensional (±0,5 mm); el umbral de "
    "resolución se deriva de ella (ver design.md, Assumptions & Limits)"
)
REFERENCE_RECORD = "AWS D1.1 — Inspección: registro de la inspección"

#: The viewing-condition limits as printed in the ficha (single source: the module).
CAPTURE_LIMITS_TEXT = (
    f"ISO 17637, apartado 4: iluminancia ≥ {capture_conditions.ILLUMINANCE_MIN_LX:g} lx "
    f"(se recomiendan {capture_conditions.ILLUMINANCE_RECOMMENDED_LX:g} lx), distancia "
    f"≤ {capture_conditions.DISTANCE_MAX_MM:g} mm y ángulo ≥ {capture_conditions.ANGLE_MIN_DEG:g}°"
)

CLAUSE_NUMBERING_NOTE = (
    "Las referencias citan la norma y el área de requisito aplicable. Los "
    "números de cláusula dependen de la edición de AWS D1.1 vigente en el "
    "proyecto y deben ser confirmados por el inspector responsable."
)


@dataclass(frozen=True)
class FichaImage:
    """An annotated image to embed, referenced by BARE FILENAME.

    The filename is resolved by WeasyPrint against the `base_url` the server
    passes (the joint's artifacts directory), so no URL is ever built from
    untrusted text.
    """

    filename: str
    label: str = ""


@dataclass(frozen=True)
class FichaRow:
    """One measured characteristic, judged against one acceptance criterion."""

    label: str
    measured: str
    threshold: str
    verdict: str
    provenance: str
    reference: str
    kind: str
    measurement_id: str
    recorded_at: str
    fired_rules: List[str] = field(default_factory=list)
    cause: Optional[str] = None

    def to_payload(self) -> Dict[str, Any]:
        return {
            "label": self.label,
            "measured": self.measured,
            "threshold": self.threshold,
            "verdict": self.verdict,
            "provenance": self.provenance,
            "reference": self.reference,
            "kind": self.kind,
            "measurement_id": self.measurement_id,
            "recorded_at": self.recorded_at,
            "fired_rules": list(self.fired_rules),
            "cause": self.cause,
        }


@dataclass(frozen=True)
class FichaSection:
    title: str
    rows: List[FichaRow] = field(default_factory=list)

    def to_payload(self) -> Dict[str, Any]:
        return {"title": self.title, "rows": [row.to_payload() for row in self.rows]}


@dataclass(frozen=True)
class Ficha:
    """The whole report as a value object — renderable, serialisable, pure."""

    joint_id: str
    generated_at: str
    overall_verdict: str
    sections: List[FichaSection]
    images: List[FichaImage] = field(default_factory=list)
    measurement_count: int = 0
    #: ISO 17637 record, viewing conditions, model output, advisor, provenance.
    context: Optional[ficha_context.FichaContextView] = None

    def to_payload(self) -> Dict[str, Any]:
        payload = {
            "joint_id": self.joint_id,
            "generated_at": self.generated_at,
            "overall_verdict": self.overall_verdict,
            "measurement_count": self.measurement_count,
            "sections": [section.to_payload() for section in self.sections],
            "images": [image.filename for image in self.images],
        }
        if self.context is not None:
            payload["context"] = self.context.to_payload()
        return payload


# --- formatting helpers ---------------------------------------------------


def _number(value: Any, unit: str, decimals: int = 2) -> str:
    if value is None:
        return NOT_APPLICABLE
    try:
        return f"{float(value):.{decimals}f} {unit}".strip()
    except (TypeError, ValueError):  # pragma: no cover - non-numeric value_json
        return NOT_APPLICABLE


def _at_most(value: float, unit: str) -> str:
    return f"≤ {float(value):.1f} {unit}".strip()


def _between(low: float, high: float, unit: str) -> str:
    return f"{float(low):.1f} – {float(high):.1f} {unit}".strip()


def _at_least(value: float, unit: str) -> str:
    return f"≥ {float(value):.1f} {unit}".strip()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- rule attribution -----------------------------------------------------
#
# Rules are matched to rows by KEYWORD, not by exact string equality: the rule
# names embed the active threshold ("global area rule (AWS D1.1, threshold=2.0%)"),
# so a non-default threshold would silently break equality matching and drop the
# attribution from a RECHAZADO row. Keywords survive a retuned threshold.

_ROW_RULE_KEYWORDS = {
    "global_area": "global area rule",
    "critical_area": "critical sub-zone rule",
    "angle": "included angle",
    "root_gap": "root gap",
}


def _rules_for(key: str, fired_rules: Sequence[str]) -> List[str]:
    keyword = _ROW_RULE_KEYWORDS[key]
    return [rule for rule in fired_rules if keyword in rule.lower()]


def _row_verdict(measurement: MeasurementRecord, matched: Sequence[str]) -> str:
    """A row is only RECHAZADO when ITS OWN rule fired.

    NO MEDIBLE propagates to every row of the measurement: nothing was measured,
    so no characteristic can be judged.
    """
    if measurement.verdict == VERDICT_NO_MEDIBLE:
        return VERDICT_NO_MEDIBLE
    return VERDICT_RECHAZADO if matched else VERDICT_APROBADO


# --- row builders ---------------------------------------------------------


def _base_row_kwargs(measurement: MeasurementRecord) -> Dict[str, Any]:
    return {
        "provenance": measurement.provenance,
        "kind": measurement.kind,
        "measurement_id": measurement.id,
        "recorded_at": measurement.created_at,
        "cause": measurement.cause,
    }


def _acceptance_row(
    measurement: MeasurementRecord,
    *,
    rule_key: str,
    label: str,
    measured: str,
    threshold: str,
    reference: str,
) -> FichaRow:
    matched = _rules_for(rule_key, measurement.fired_rules)
    return FichaRow(
        label=label,
        measured=measured,
        threshold=threshold,
        verdict=_row_verdict(measurement, matched),
        reference=reference,
        fired_rules=matched,
        **_base_row_kwargs(measurement),
    )


def _trace_row(measurement: MeasurementRecord) -> FichaRow:
    """One line per measurement: what was inspected, when, by which provenance.

    This row carries the measurement's FULL fired-rule list, so a rule that no
    acceptance row recognises is still visible in the document.
    """
    return FichaRow(
        label=KIND_LABELS.get(measurement.kind, measurement.kind),
        measured=measurement.created_at,
        threshold=NOT_APPLICABLE,
        verdict=measurement.verdict,
        reference=REFERENCE_RECORD,
        fired_rules=list(measurement.fired_rules),
        **_base_row_kwargs(measurement),
    )


def _contaminant_rows(measurement: MeasurementRecord) -> List[FichaRow]:
    value: Mapping[str, Any] = measurement.value or {}
    return [
        _acceptance_row(
            measurement,
            rule_key="global_area",
            label="Área contaminada global",
            measured=_number(value.get("global_area_pct"), "%"),
            threshold=_at_most(contaminant_rules.GLOBAL_AREA_THRESHOLD_PCT, "%"),
            reference=REFERENCE_CLEANLINESS,
        ),
        _acceptance_row(
            measurement,
            rule_key="critical_area",
            label="Área contaminada en sub-zona crítica (junto al bisel)",
            measured=_number(value.get("critical_area_pct"), "%"),
            threshold=_at_most(contaminant_rules.CRITICAL_AREA_THRESHOLD_PCT, "%"),
            reference=REFERENCE_CLEANLINESS,
        ),
    ]


def _vgroove_geometry_rows(measurement: MeasurementRecord) -> List[FichaRow]:
    value: Mapping[str, Any] = measurement.value or {}
    return [
        _acceptance_row(
            measurement,
            rule_key="angle",
            label="Ángulo incluido del bisel",
            measured=_number(value.get("angle_deg"), "°"),
            threshold=_between(
                vgroove_rules.ANGLE_MIN_DEG, vgroove_rules.ANGLE_MAX_DEG, "°"
            ),
            reference=REFERENCE_GROOVE_ANGLE,
        )
    ]


def _vgroove_dimensional_rows(measurement: MeasurementRecord) -> List[FichaRow]:
    value: Mapping[str, Any] = measurement.value or {}
    rows = [
        _acceptance_row(
            measurement,
            rule_key="root_gap",
            label="Abertura de raíz",
            measured=_number(value.get("root_gap_mm"), "mm"),
            threshold=_between(
                vgroove_rules.GAP_MIN_MM, vgroove_rules.GAP_MAX_MM, "mm"
            ),
            reference=REFERENCE_ROOT_OPENING,
        )
    ]
    # Manual inspector entries carry no calibration factor (there is no image to
    # calibrate against), so the row is emitted only when the pipeline produced
    # the field at all.
    if "K_px_mm" in value:
        rows.append(
            FichaRow(
                label="Calibración de la captura (K)",
                measured=_number(value.get("K_px_mm"), "px/mm"),
                threshold=_at_least(MINIMUM_K_PX_MM, "px/mm"),
                verdict=_row_verdict(measurement, ()),
                reference=REFERENCE_MEASUREMENT,
                fired_rules=[],
                **_base_row_kwargs(measurement),
            )
        )
    return rows


def _unattributed_rules(
    measurement: MeasurementRecord, rows: Sequence[FichaRow]
) -> List[str]:
    """Fired rules no acceptance row recognised.

    Belt and braces for a future rule string: a RECHAZADO measurement whose rule
    matched no keyword would otherwise render as a page of APROBADO rows. The
    leftovers are pushed onto the measurement's primary row instead, which then
    reads RECHAZADO like the measurement does.
    """
    attributed = {rule for row in rows for rule in row.fired_rules}
    return [rule for rule in measurement.fired_rules if rule not in attributed]


def _with_leftovers(
    measurement: MeasurementRecord, rows: List[FichaRow]
) -> List[FichaRow]:
    leftovers = _unattributed_rules(measurement, rows)
    if not leftovers or not rows:
        return rows
    primary = rows[0]
    rows[0] = FichaRow(
        label=primary.label,
        measured=primary.measured,
        threshold=primary.threshold,
        verdict=(
            primary.verdict
            if measurement.verdict == VERDICT_NO_MEDIBLE
            else VERDICT_RECHAZADO
        ),
        provenance=primary.provenance,
        reference=primary.reference,
        kind=primary.kind,
        measurement_id=primary.measurement_id,
        recorded_at=primary.recorded_at,
        fired_rules=list(primary.fired_rules) + leftovers,
        cause=primary.cause,
    )
    return rows


# --- public API -----------------------------------------------------------


def normalize_images(names: Iterable[Any]) -> List[FichaImage]:
    """Keep only plain, embeddable image file names.

    A name with a path separator, a parent reference or an unexpected suffix is
    DROPPED, not sanitised: these come off a directory listing, so anything
    surprising is a bug or an attack, never a filename to repair.
    """
    kept: List[FichaImage] = []
    for name in names:
        if isinstance(name, FichaImage):
            candidate, label = name.filename, name.label
        else:
            candidate, label = str(name), ""
        if candidate != os.path.basename(candidate) or ".." in candidate:
            continue
        if not candidate.lower().endswith(ALLOWED_IMAGE_SUFFIXES):
            continue
        kept.append(FichaImage(filename=candidate, label=label or candidate))
    return kept


def collect_images(settings: Settings, joint_id: str) -> List[FichaImage]:
    """Annotated images already written for this joint, oldest name first.

    NOTE (Slice 4b report): as of this slice NOTHING writes into
    `data/artifacts/<joint_id>/` — neither Slice 3a's inspection service nor
    Slice 3b's ONNX service persists an annotated frame, although the design's
    ADR "Annotated-image location" and `api/settings.py` both reserve the
    directory. The reader is implemented and tested; the producer is a real gap
    and is reported as one rather than silently skipped.
    """
    validate_id(joint_id, "joint_id")
    directory = Path(settings.artifacts_dir) / joint_id
    if not directory.is_dir():
        return []
    names = sorted(
        entry.name
        for entry in directory.iterdir()
        if entry.is_file() and entry.name != PDF_FILENAME
    )
    return normalize_images(names)


def overall_verdict(measurements: Sequence[MeasurementRecord]) -> str:
    """Worst verdict wins: RECHAZADO > NO MEDIBLE > APROBADO."""
    if not measurements:
        return NOT_APPLICABLE
    return max(
        (m.verdict for m in measurements),
        key=lambda verdict: _VERDICT_SEVERITY.get(verdict, 0),
    )


def build_ficha(
    measurements: Sequence[MeasurementRecord],
    *,
    joint_id: str,
    images: Iterable[Any] = (),
    generated_at: Optional[str] = None,
    context: Optional[FichaContext] = None,
) -> Ficha:
    """Fold a joint's measurement history into the four ficha sections.

    Every section is always present, even when the joint has no measurement of
    that kind: an inspector reading "Dimensionalidad: sin datos" learns that the
    V-groove was never measured, whereas a missing section reads as an oversight.

    ``context`` is what the client adds (ISO 17637 inputs, viewing conditions,
    advisor, model output). Without it the report still prints the thirteen
    ISO 17637 fields, each as "No registrado".
    """
    rows: Dict[str, List[FichaRow]] = {title: [] for title in SECTION_ORDER}

    for measurement in measurements:
        rows[SECTION_TRAZABILIDAD].append(_trace_row(measurement))

        if measurement.kind == KIND_CONTAMINANT:
            rows[SECTION_DEFECTOLOGIA].extend(
                _with_leftovers(measurement, _contaminant_rows(measurement))
            )
        elif measurement.kind == KIND_VGROOVE:
            geometry = _with_leftovers(
                measurement, _vgroove_geometry_rows(measurement)
            )
            dimensional = _vgroove_dimensional_rows(measurement)
            rows[SECTION_GEOMETRIA].extend(geometry)
            rows[SECTION_DIMENSIONALIDAD].extend(dimensional)

    overall = overall_verdict(measurements)
    return Ficha(
        joint_id=joint_id,
        generated_at=generated_at or _utc_now(),
        overall_verdict=overall,
        sections=[
            FichaSection(title=title, rows=rows[title]) for title in SECTION_ORDER
        ],
        images=normalize_images(images),
        measurement_count=len(measurements),
        context=ficha_context.build_context_view(
            context or FichaContext(),
            joint_id=joint_id,
            measurements=measurements,
            overall_verdict=overall,
        ),
    )


_ENVIRONMENT: Optional[Environment] = None


def template_environment() -> Environment:
    """The process-wide Jinja environment. Autoescaping is ON and stays ON."""
    global _ENVIRONMENT
    if _ENVIRONMENT is None:
        _ENVIRONMENT = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            # A literal `True`, not `select_autoescape(...)`: the selector
            # returns a CALLABLE that decides per template name, which makes the
            # invariant unassertable and would silently stop escaping if a
            # template were ever loaded under a different extension. There is
            # exactly one template here and it is HTML — escape everything.
            autoescape=True,
            trim_blocks=True,
            lstrip_blocks=True,
        )
    return _ENVIRONMENT


def render_html(ficha: Ficha) -> str:
    """Render the ficha to HTML. No native dependency, no I/O."""
    template = template_environment().get_template(TEMPLATE_NAME)
    return template.render(
        ficha=ficha,
        clause_note=CLAUSE_NUMBERING_NOTE,
        not_applicable=NOT_APPLICABLE,
        capture_limits=CAPTURE_LIMITS_TEXT,
    )


class PdfEngineUnavailableError(RuntimeError):
    """WeasyPrint (or one of its native libraries) is not usable here.

    A 503, not a 500: the request was valid and the code is fine — the DEPLOYMENT
    is missing Pango/Cairo/GDK-Pixbuf. See the api `Dockerfile`.
    """

    http_status = 503


def render_pdf(html: str, *, base_url: Optional[str] = None) -> bytes:
    """Convert rendered HTML to PDF bytes via WeasyPrint.

    `base_url` is what resolves the bare image filenames in the document, and it
    is always a server-owned directory — the joint's artifacts directory — never
    anything derived from request input.

    The import is deliberately lazy: `api.services.ficha_service` must remain
    importable (and unit-testable) on a host without the native GTK stack.
    """
    try:
        from weasyprint import HTML
    except (ImportError, OSError) as exc:  # pragma: no cover - deployment fault
        raise PdfEngineUnavailableError(
            "PDF rendering is unavailable: WeasyPrint and its native "
            f"Pango/Cairo/GDK libraries are not installed ({exc})"
        ) from exc

    return HTML(string=html, base_url=base_url).write_pdf()


@dataclass(frozen=True)
class GeneratedFicha:
    """The PDF for this request plus the joint's stored record.

    ``record`` may be an earlier, fuller ficha: see :func:`generate_ficha`.
    """

    joint_id: str
    pdf_bytes: bytes
    pdf_path: Path
    ficha: Ficha
    record: fichas_store.FichaRecord


def _holds_client_context(record: Optional[fichas_store.FichaRecord]) -> bool:
    """Whether replacing ``record`` with a basic ficha would lose inspector data.

    Rows written before the flag existed but with a context are presumed to.
    """
    if record is None:
        return False
    payload = record.payload
    return bool(payload.get(CLIENT_CONTEXT_KEY, "context" in payload))


def _replace_file(path: Path, content: bytes) -> None:
    """Write then rename, so a reader never sees half a document."""
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(content)
    os.replace(temporary, path)


def generate_ficha(
    database: Database,
    settings: Settings,
    joint_id: str,
    context: Optional[FichaContext] = None,
) -> GeneratedFicha:
    """Render the joint's ficha and store it.

    A basic ficha (no client context) is returned but NOT stored when the stored
    one has client context: opening the basic version must never erase the
    inspector's record.

    Ordering: the PDF is written to disk BEFORE the row is upserted, so a
    `pdf_path` in the database always points at a file that exists. Callers must
    have already established that the joint HAS measurements — an empty history
    is a 404 at the router, not an empty document here.
    """
    validate_id(joint_id, "joint_id")

    measurements = measurements_store.list_measurements(database, joint_id)
    images = collect_images(settings, joint_id)
    ficha = build_ficha(measurements, joint_id=joint_id, images=images, context=context)

    directory = Path(settings.artifacts_dir) / joint_id
    directory.mkdir(parents=True, exist_ok=True)

    html = render_html(ficha)
    pdf_bytes = render_pdf(html, base_url=str(directory) + os.sep)

    pdf_path = directory / PDF_FILENAME
    has_context = context is not None and context != FichaContext()
    with _STORE_LOCK:
        record = fichas_store.get_ficha(database, joint_id)
        if has_context or not _holds_client_context(record):
            _replace_file(pdf_path, pdf_bytes)
            record = fichas_store.save_ficha(
                database,
                joint_id=joint_id,
                payload={**ficha.to_payload(), CLIENT_CONTEXT_KEY: has_context},
                pdf_path=str(pdf_path),
                created_at=ficha.generated_at,
            )
    return GeneratedFicha(
        joint_id=joint_id,
        pdf_bytes=pdf_bytes,
        pdf_path=pdf_path,
        ficha=ficha,
        record=record,
    )


__all__ = [
    "ALLOWED_IMAGE_SUFFIXES",
    "CLAUSE_NUMBERING_NOTE",
    "PDF_FILENAME",
    "SECTION_ORDER",
    "Ficha",
    "FichaImage",
    "FichaRow",
    "FichaSection",
    "GeneratedFicha",
    "PdfEngineUnavailableError",
    "build_ficha",
    "collect_images",
    "generate_ficha",
    "normalize_images",
    "overall_verdict",
    "render_html",
    "render_pdf",
    "template_environment",
]
