"""Streamlit thin client for the welding-inspection platform (Slice 4a).

Spec: `welding-inspection` — "Deployment": the `ui` service is a Streamlit
process reachable at http://localhost:8501 that calls the `api` service for ALL
inference, measurement, recovery and ficha operations.

WHAT THIS FILE IS NOT ALLOWED TO DO
-----------------------------------
No model loading, no OpenCV, no ONNX Runtime, no database. Every operation is an
HTTP call through `ui.api_client.ApiClient`; the only image handling left is
Pillow, and only to draw the capture guide and read a frame's size.
`tests/integration/test_ui_thin_client_guard.py` fails the build if that ever
regresses.

The four-step operator flow (Datos -> Inspeccion -> Validacion -> Reporte) is
unchanged — this is a re-plumbing of where the work happens, not a UX redesign.

Two behaviours are spec-load-bearing and must not be "tidied":

* **NO MEDIBLE causes are printed VERBATIM** from the API response. There is no
  translation table and no closed list of causes anywhere in this file: the
  `measurement-recovery` taxonomy is explicitly non-exhaustive, so a new module
  cause must reach the operator without a UI change.
* **The golden-pattern 422 is shown as the operator-facing rejection it is**
  (no ArUco marker in the reference frame), not as a generic failure. It is a
  capture rejection, NOT a NO MEDIBLE, and it never enters the recovery flow.
"""

from __future__ import annotations

import io
from datetime import datetime

import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw

import fichas_config as fc
from ui.api_client import ApiClient, ApiError, api_base_url
from ui.capture_guide import (
    DEFAULT_HEIGHT_FRACTION,
    DEFAULT_WIDTH_FRACTION,
    format_rect,
    guide_bbox,
)

st.set_page_config(
    page_title="Sistema de Fichas Tecnicas de Soldadura",
    page_icon=":clipboard:",
    layout="wide",
)

st.markdown(
    """
<style>
    .main { background-color: #0e1117; color: #fafafa; }
    .stButton>button {
        background-color: #ff4b4b; color: white; border-radius: 10px;
        border: none; padding: 10px 24px; font-weight: bold; width: 100%;
    }
    .stButton>button:hover { background-color: #ff6b6b; }
    h1, h2, h3 { color: #ff4b4b; font-family: 'Helvetica Neue', sans-serif; }
    .report-box {
        border: 1px solid #444; padding: 20px; border-radius: 10px;
        background-color: #262730; margin-bottom: 20px;
    }
</style>
""",
    unsafe_allow_html=True,
)

NO_MEDIBLE = "NO MEDIBLE"
STEPS = ["1. Datos de Entrada", "2. Inspeccion", "3. Validacion", "4. Reporte"]

#: Manual-entry field sets, keyed exactly like the module result fields the API
#: validates (`api.storage.recovery.evaluate_manual_value`).
MANUAL_FIELDS = {
    "vgroove": [
        ("angle_deg", "Angulo incluido medido (grados)", 0.0, 180.0, 60.0),
        ("root_gap_mm", "Separacion de raiz medida (mm)", 0.0, 50.0, 2.5),
    ],
    "contaminant": [
        ("global_area_pct", "Area contaminada global medida (%)", 0.0, 100.0, 0.0),
        ("critical_area_pct", "Area contaminada en subzona critica (%)", 0.0, 100.0, 0.0),
    ],
}


# --------------------------------------------------------------------------
# Session state
# --------------------------------------------------------------------------

def new_ficha() -> dict:
    return {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "joint_id": None,
        "manual_data": {},
        "auto_data": {},
        "measurements": {},  # kind -> latest API response
        "recovery": {},  # measurement_id -> latest recovery state
        "pattern_id": None,
        "step": 1,
    }


if "ficha" not in st.session_state:
    st.session_state.ficha = new_ficha()

ficha = st.session_state.ficha


@st.cache_resource
def get_client() -> ApiClient:
    """One pooled HTTP client per Streamlit server process."""
    return ApiClient()


api = get_client()


def remember_joint(response: dict) -> None:
    """Every measurement response echoes the server-minted joint id."""
    if response.get("joint_id"):
        ficha["joint_id"] = response["joint_id"]


def store_measurement(kind: str, response: dict) -> None:
    ficha["measurements"][kind] = response
    remember_joint(response)


def upload_bytes(uploaded) -> bytes:
    uploaded.seek(0)
    return uploaded.read()


# --------------------------------------------------------------------------
# Sidebar — connection status only. No model paths: there are no local models.
# --------------------------------------------------------------------------

st.sidebar.title("Configuracion")
st.sidebar.caption(f"API: {api_base_url()}")

if st.sidebar.button("Comprobar conexion con la API"):
    try:
        health = api.health()
        st.sidebar.success(
            f"API OK (workers={health.get('workers')})"
        )
    except ApiError as exc:
        st.sidebar.error(f"La API respondio {exc.status_code}: {exc.detail}")
    except Exception as exc:  # network-level failure: wrong host, service down
        st.sidebar.error(f"No se pudo contactar la API: {exc}")

st.sidebar.markdown("---")
if st.sidebar.button("Nueva Ficha"):
    st.session_state.ficha = new_ficha()
    st.rerun()

st.title("Sistema de Gestion de Calidad de Soldadura")

current_step = ficha["step"]
st.progress(current_step / 4)
st.subheader(f"Paso {current_step}: {STEPS[current_step - 1]}")


# --------------------------------------------------------------------------
# Shared renderers
# --------------------------------------------------------------------------

def render_verdict(response: dict) -> None:
    verdict = response.get("verdict", "?")
    if verdict == NO_MEDIBLE:
        # VERBATIM: whatever the module said, straight to the operator.
        st.warning(f"{NO_MEDIBLE}: {response.get('cause')}")
    elif verdict == "RECHAZADO":
        st.error(f"RECHAZADO — reglas: {', '.join(response.get('fired_rules') or [])}")
    else:
        st.success("APROBADO")


def render_recovery(kind: str, response: dict, *, pattern_id=None, bbox=None) -> None:
    """Guided recapture for a NO MEDIBLE measurement.

    Spec: `measurement-recovery` — "Guided Recapture on NO MEDIBLE",
    "Recapture Attempt Limit", "Manual Inspector Entry".
    """
    measurement_id = response.get("measurement_id")
    if not measurement_id:
        return

    state = ficha["recovery"].get(measurement_id, {})
    attempts = state.get("attempts", 0)
    unlocked = bool(state.get("unlocked_manual"))
    # The cause shown is always the most recent one the modules produced.
    cause = state.get("last_cause") or response.get("cause")

    st.markdown("#### Recaptura guiada")
    st.info(f"Causa diagnosticada por el modulo: **{cause}**")
    st.caption(f"Intentos de recaptura usados: {attempts} de 3")

    if not unlocked:
        retry = st.file_uploader(
            "Nueva captura corrigiendo la causa indicada",
            type=["jpg", "jpeg", "png"],
            key=f"retry_{measurement_id}",
        )
        if retry is not None and st.button(
            "Reintentar medicion", key=f"retry_btn_{measurement_id}"
        ):
            try:
                outcome = api.recovery_attempt(
                    measurement_id,
                    image_bytes=upload_bytes(retry),
                    filename=retry.name,
                    pattern_id=pattern_id,
                    bbox=bbox,
                )
            except ApiError as exc:
                st.error(f"La API rechazo la recaptura ({exc.status_code}): {exc.detail}")
            else:
                ficha["recovery"][measurement_id] = outcome
                if outcome.get("verdict") != NO_MEDIBLE and outcome.get("measurement"):
                    store_measurement(kind, outcome["measurement"])
                    st.success("Medicion recuperada con la nueva captura.")
                st.rerun()
        return

    st.warning(
        "Se agotaron los 3 intentos de recaptura. Habilitada la carga manual del "
        "inspector; el valor se evalua con las mismas reglas AWS D1.1 y queda "
        "marcado con procedencia 'manual'."
    )
    with st.form(f"manual_{measurement_id}"):
        values = {}
        for key, label, low, high, default in MANUAL_FIELDS[kind]:
            values[key] = st.number_input(
                label, min_value=low, max_value=high, value=default, step=0.1
            )
        if st.form_submit_button("Registrar medicion manual"):
            try:
                record = api.recovery_manual(measurement_id, values)
            except ApiError as exc:
                st.error(f"Carga manual rechazada ({exc.status_code}): {exc.detail}")
            else:
                store_measurement(kind, {**record, "cause": None})
                st.success(
                    f"Registrada como {record.get('verdict')} "
                    f"(procedencia: {record.get('provenance')})."
                )
                st.rerun()


def render_measurement(kind: str, *, pattern_id=None, bbox=None) -> None:
    response = ficha["measurements"].get(kind)
    if not response:
        return
    render_verdict(response)
    if response.get("verdict") == NO_MEDIBLE:
        render_recovery(kind, response, pattern_id=pattern_id, bbox=bbox)


def render_detections(payload: dict, caption: str) -> None:
    detections = payload.get("detections") or []
    st.caption(f"{caption} — motor: {payload.get('backend')}")
    if not detections:
        st.success("Sin detecciones.")
        return
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Clase": det["class_name"],
                    "Confianza": round(det["confidence"], 3),
                    "Caja (x1,y1,x2,y2)": ", ".join(
                        str(round(value, 1)) for value in det["bbox"]
                    ),
                }
                for det in detections
            ]
        ),
        use_container_width=True,
    )


def draw_capture_guide(image: Image.Image, bbox) -> Image.Image:
    """Overlay the fixed capture guide so the operator can align the joint."""
    preview = image.copy().convert("RGB")
    x, y, width, height = bbox
    draw = ImageDraw.Draw(preview)
    thickness = max(2, min(preview.size) // 200)
    draw.rectangle([x, y, x + width, y + height], outline=(255, 75, 75), width=thickness)
    return preview


# --------------------------------------------------------------------------
# STEP 1 — Datos de entrada, patron dorado y contaminacion (Modulo A)
# --------------------------------------------------------------------------

if current_step == 1:
    st.markdown("### Ingreso de Datos Manuales (Pre-Soldadura)")

    with st.expander("Patron dorado (Modulo A)", expanded=True):
        st.caption(
            "El patron dorado es la referencia estadistica de material limpio. "
            "Se selecciona uno existente o se captura uno nuevo."
        )
        filter_cols = st.columns(2)
        material_filter = filter_cols[0].text_input("Filtrar por material", key="pat_material")
        lote_filter = filter_cols[1].text_input("Filtrar por lote", key="pat_lote")

        patterns = []
        try:
            patterns = api.list_patterns(material=material_filter, lote=lote_filter)
        except ApiError as exc:
            st.error(f"No se pudieron listar los patrones ({exc.status_code}): {exc.detail}")
        except Exception as exc:
            st.error(f"No se pudo contactar la API: {exc}")

        if patterns:
            labels = {
                f"{p['material']} / {p['lote']} — {p['capture_date']} ({p['id'][:8]})": p["id"]
                for p in patterns
            }
            chosen = st.selectbox("Patron dorado", list(labels))
            ficha["pattern_id"] = labels[chosen]
        else:
            st.info("No hay patrones para ese filtro. Capture uno nuevo abajo.")

        with st.form("new_pattern"):
            st.markdown("**Capturar patron nuevo**")
            ref_file = st.file_uploader(
                "Imagen de referencia (debe contener el marcador ArUco)",
                type=["jpg", "jpeg", "png"],
                key="pattern_ref",
            )
            cols = st.columns(2)
            new_material = cols[0].text_input("Material", key="new_pat_material")
            new_lote = cols[1].text_input("Lote", key="new_pat_lote")
            use_guide_roi = st.checkbox(
                "Usar la guia de encuadre como ROI de inspeccion", value=True
            )
            if st.form_submit_button("Capturar patron"):
                if ref_file is None or not new_material or not new_lote:
                    st.error("Imagen, material y lote son obligatorios.")
                else:
                    payload = upload_bytes(ref_file)
                    roi = None
                    if use_guide_roi:
                        with Image.open(io.BytesIO(payload)) as reference:
                            roi = format_rect(guide_bbox(*reference.size))
                    try:
                        record = api.create_pattern(
                            image_bytes=payload,
                            filename=ref_file.name,
                            material=new_material,
                            lote=new_lote,
                            roi=roi,
                        )
                    except ApiError as exc:
                        if exc.status_code == 422:
                            # Capture-time ArUco rejection: tell the operator WHY
                            # and what to do. This is not a NO MEDIBLE.
                            st.error(
                                "Captura de patron RECHAZADA por el modulo: "
                                f"{exc.detail}"
                            )
                            st.info(
                                "El patron no se guardo. Coloque el marcador ArUco "
                                "completo y visible dentro del encuadre y repita la "
                                "captura."
                            )
                        else:
                            st.error(f"Error {exc.status_code}: {exc.detail}")
                    else:
                        ficha["pattern_id"] = record["id"]
                        st.success(f"Patron capturado: {record['id']}")
                        st.rerun()

    with st.expander("Inspeccion de superficie (Pre-Soldadura)", expanded=True):
        surf_file = st.file_uploader(
            "Imagen de la superficie del material base",
            type=["jpg", "jpeg", "png"],
            key="surf_uploader",
        )
        if surf_file is not None:
            st.image(surf_file, caption="Superficie material", use_container_width=True)
            cols = st.columns(2)

            if cols[0].button("Detectar contaminacion (Modulo A)"):
                if not ficha["pattern_id"]:
                    st.error("Seleccione o capture un patron dorado primero.")
                else:
                    try:
                        response = api.inspect_contaminant(
                            image_bytes=upload_bytes(surf_file),
                            filename=surf_file.name,
                            pattern_id=ficha["pattern_id"],
                            joint_id=ficha["joint_id"],
                        )
                    except ApiError as exc:
                        st.error(f"Error {exc.status_code}: {exc.detail}")
                    else:
                        store_measurement("contaminant", response)

            if cols[1].button("Detectar defectos de superficie (YOLO)"):
                try:
                    payload = api.infer(
                        "surface",
                        image_bytes=upload_bytes(surf_file),
                        filename=surf_file.name,
                    )
                except ApiError as exc:
                    st.error(f"Error {exc.status_code}: {exc.detail}")
                else:
                    ficha["auto_data"]["surface_inference"] = payload

        render_measurement("contaminant", pattern_id=ficha["pattern_id"])
        if ficha["auto_data"].get("surface_inference"):
            render_detections(
                ficha["auto_data"]["surface_inference"], "Defectos de superficie"
            )

    with st.form("manual_data_form"):
        st.markdown("#### Ficha de Trazabilidad")
        cols = st.columns(3)
        for index, field in enumerate(fc.TRAZABILIDAD_FIELDS["manual"]):
            with cols[index % 3]:
                key = field["key"]
                value = ficha["manual_data"].get(key)
                if field["type"] == "number":
                    st.number_input(
                        field["label"], key=key, step=field.get("step", 1.0),
                        value=value if value else 0.0,
                    )
                else:
                    st.text_input(field["label"], key=key, value=value or "")

        st.markdown("---")
        left, right = st.columns(2)
        with left:
            st.markdown("#### Geometria (Config)")
            for field in fc.GEOMETRIA_FIELDS["manual"]:
                key = field["key"]
                value = ficha["manual_data"].get(key)
                if field["type"] == "number":
                    st.number_input(
                        field["label"], key=key, step=field.get("step", 1.0),
                        value=value if value else 0.0,
                    )
                else:
                    st.text_input(field["label"], key=key, value=value or "")
        with right:
            st.markdown("#### Dimensionalidad (Datos)")
            for field in fc.DIMENSIONALIDAD_FIELDS["manual"]:
                key = field["key"]
                value = ficha["manual_data"].get(key)
                if field["type"] == "number":
                    st.number_input(
                        field["label"], key=key, step=field.get("step", 1.0),
                        value=value if value else 0.0,
                    )
                else:
                    st.text_input(field["label"], key=key, value=value or "")

        st.markdown("---")
        st.markdown("#### Defectologia (Normativa)")
        for field in fc.DEFECTOLOGIA_FIELDS["manual"]:
            key = field["key"]
            value = ficha["manual_data"].get(key)
            if field["type"] == "selectbox":
                options = field["options"]
                st.selectbox(
                    field["label"], options, key=key,
                    index=options.index(value) if value in options else 0,
                )
            else:
                st.text_input(field["label"], key=key, value=value or "")

        if st.form_submit_button("Guardar y Continuar"):
            for field_list in (
                fc.TRAZABILIDAD_FIELDS["manual"],
                fc.GEOMETRIA_FIELDS["manual"],
                fc.DIMENSIONALIDAD_FIELDS["manual"],
                fc.DEFECTOLOGIA_FIELDS["manual"],
            ):
                for field in field_list:
                    ficha["manual_data"][field["key"]] = st.session_state[field["key"]]
            ficha["step"] = 2
            st.rerun()


# --------------------------------------------------------------------------
# STEP 2 — Inspeccion: metrologia de la junta (Modulo B) + defectos de cordon
# --------------------------------------------------------------------------

elif current_step == 2:
    st.markdown("### Inspeccion y Deteccion")

    st.caption(
        "El encuadre fijo define el ROI que el Modulo B mide. Alinee la junta "
        "dentro del recuadro rojo antes de capturar; no hay dibujo libre."
    )
    cols = st.columns(2)
    width_fraction = cols[0].slider(
        "Ancho de la guia (fraccion del encuadre)", 0.20, 1.0, DEFAULT_WIDTH_FRACTION, 0.05
    )
    height_fraction = cols[1].slider(
        "Alto de la guia (fraccion del encuadre)", 0.20, 1.0, DEFAULT_HEIGHT_FRACTION, 0.05
    )

    uploaded_file = st.file_uploader(
        "Cargar imagen de la junta / cordon", type=["jpg", "jpeg", "png"]
    )

    if uploaded_file is not None:
        payload = upload_bytes(uploaded_file)
        with Image.open(io.BytesIO(payload)) as frame:
            image_size = frame.size
            bbox = guide_bbox(
                *image_size,
                width_fraction=width_fraction,
                height_fraction=height_fraction,
            )
            preview = draw_capture_guide(frame, bbox)

        st.image(
            preview,
            caption=f"Guia de encuadre (ROI enviado): {format_rect(bbox)}",
            use_container_width=True,
        )
        ficha["auto_data"]["bbox"] = list(bbox)

        action_cols = st.columns(2)
        if action_cols[0].button("Medir junta en V (Modulo B)"):
            try:
                response = api.inspect_vgroove(
                    image_bytes=payload,
                    filename=uploaded_file.name,
                    bbox=bbox,
                    joint_id=ficha["joint_id"],
                )
            except ApiError as exc:
                st.error(f"Error {exc.status_code}: {exc.detail}")
            else:
                store_measurement("vgroove", response)

        if action_cols[1].button("Detectar defectos de cordon (YOLO)"):
            try:
                ficha["auto_data"]["weld_inference"] = api.infer(
                    "weld", image_bytes=payload, filename=uploaded_file.name
                )
            except ApiError as exc:
                st.error(f"Error {exc.status_code}: {exc.detail}")

    render_measurement("vgroove", bbox=tuple(ficha["auto_data"].get("bbox", ())) or None)
    if ficha["auto_data"].get("weld_inference"):
        render_detections(ficha["auto_data"]["weld_inference"], "Defectos de cordon")

    nav = st.columns(2)
    if nav[0].button("Volver"):
        ficha["step"] = 1
        st.rerun()
    if nav[1].button("Continuar a Validacion"):
        ficha["step"] = 3
        st.rerun()


# --------------------------------------------------------------------------
# STEP 3 — Validacion humana
# --------------------------------------------------------------------------

elif current_step == 3:
    st.markdown("### Resultados y Validacion")

    if not ficha["measurements"]:
        st.info("Todavia no hay mediciones registradas para esta junta.")

    for kind, label in (("contaminant", "Modulo A — Contaminacion"),
                        ("vgroove", "Modulo B — Metrologia de junta")):
        response = ficha["measurements"].get(kind)
        if not response:
            continue
        st.markdown(f"#### {label}")
        render_verdict(response)
        summary = {
            key: value
            for key, value in response.items()
            if key not in {"joint_id", "measurement_id"} and value is not None
        }
        st.table(pd.DataFrame(list(summary.items()), columns=["Campo", "Valor"]))
        if response.get("verdict") == NO_MEDIBLE:
            render_recovery(
                kind,
                response,
                pattern_id=ficha["pattern_id"] if kind == "contaminant" else None,
                bbox=tuple(ficha["auto_data"].get("bbox", ())) or None
                if kind == "vgroove"
                else None,
            )
        st.markdown("---")

    with st.form("validation_form"):
        st.markdown("#### Validacion Humana")
        observations = st.text_area("Observaciones del Inspector")
        verdict = st.selectbox("Dictamen Final", ["APROBADO", "RECHAZADO"])
        if st.form_submit_button("Confirmar y Generar Reporte"):
            ficha["manual_data"]["observaciones"] = observations
            ficha["manual_data"]["veredicto_final"] = verdict
            ficha["step"] = 4
            st.rerun()

    if st.button("Volver a Inspeccion"):
        ficha["step"] = 2
        st.rerun()


# --------------------------------------------------------------------------
# STEP 4 — Reporte
# --------------------------------------------------------------------------

elif current_step == 4:
    st.markdown("### Fichas Tecnicas Generadas")

    manual = ficha["manual_data"]
    auto = ficha["auto_data"]

    def show_ficha(title, manual_fields, auto_fields) -> None:
        st.markdown(f"#### {title}")
        rows = {field["label"]: manual.get(field["key"], "-") for field in manual_fields}
        rows.update(
            {field["label"]: auto.get(field["key"], "-") for field in auto_fields}
        )
        st.table(pd.DataFrame(list(rows.items()), columns=["Campo", "Valor"]))

    tabs = st.tabs(["Trazabilidad", "Geometria", "Defectologia", "Dimensionalidad"])
    with tabs[0]:
        show_ficha("Ficha de Trazabilidad", fc.TRAZABILIDAD_FIELDS["manual"],
                   fc.TRAZABILIDAD_FIELDS["automatic"])
    with tabs[1]:
        show_ficha("Ficha de Geometria de Cordon", fc.GEOMETRIA_FIELDS["manual"],
                   fc.GEOMETRIA_FIELDS["automatic"])
    with tabs[2]:
        show_ficha("Ficha de Defectologia", fc.DEFECTOLOGIA_FIELDS["manual"],
                   fc.DEFECTOLOGIA_FIELDS["automatic"])
    with tabs[3]:
        show_ficha("Ficha de Dimensionalidad", fc.DIMENSIONALIDAD_FIELDS["manual"],
                   fc.DIMENSIONALIDAD_FIELDS["automatic"])

    st.markdown("---")
    if ficha["joint_id"]:
        st.markdown(
            f"[Descargar ficha tecnica (PDF)]({api.ficha_url(ficha['joint_id'])})"
        )
        st.caption(
            "La generacion del PDF la sirve el servicio api "
            "(GET /fichas/{joint_id}.pdf); se completa en la Slice 4b."
        )
    else:
        st.info("No hay mediciones asociadas: la ficha PDF se emite por junta medida.")

    if st.button("Nueva Inspeccion"):
        st.session_state.ficha = new_ficha()
        st.rerun()
