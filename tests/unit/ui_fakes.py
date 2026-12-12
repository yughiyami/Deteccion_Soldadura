"""A fake ApiClient and canned payloads for the Streamlit AppTest flows."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ui.api_client import ApiError


def measure(minimum=None, maximum=None, unit="A", confidence="verificado", reason=None,
            typical=False, note=None):
    return {"unit": unit, "minimum": minimum, "maximum": maximum, "typical": typical,
            "confidence": confidence if minimum is not None or maximum is not None else None,
            "source_ids": ["s1"] if minimum is not None else [], "reason": reason, "note": note}


def option(designation="E7018", process="SMAW", amperage=(140.0, 200.0), voltage=(23.2, 28.0)):
    return {
        "designation": designation, "process": process, "low_hydrogen": True,
        "rationale": "Unión simple: bajo hidrógeno.", "confidence": "secundario",
        "source_ids": ["s1"],
        "parameters": {
            "diameter_mm": measure(4.0, 4.0, "mm", "secundario"),
            "amperage_a": measure(*amperage, "A") if amperage[0] is not None else measure(
                unit="A", reason="E10018-D2: sin dato verificado; usar la ficha del fabricante"),
            "voltage_v": measure(*voltage, "V") if voltage[0] is not None else measure(
                unit="V", reason="E10018-D2: sin dato verificado; usar la ficha del fabricante"),
            "current": "AC / DC+", "transfer": None, "shielding_gas": None,
            "tabulated_thickness_mm": None, "notes": ["Consultar la ficha técnica del consumible."],
        },
        "preheat": {
            "status": "requerido",
            "minimum_c": measure(350.0, None, "°C", note="Las fuentes discrepan."),
            "interpass_max_c": measure(unit="°C", reason="sin dato verificado"),
            "category": None, "band": None, "application_max_c": None,
            "application_max_minutes": None, "notes": [],
        },
    }


def recommendation(material="astm_a36", label="ASTM A36", thickness=10.0, **kwargs):
    return {
        "material_id": material, "material_label": label, "load": "dinamica",
        "thickness_mm": thickness, "base_metal_temp_c": None,
        "low_temperature_service": False, "contaminant": None, "galvanized": False,
        "requires_qualified_wps": True,
        "primary": option(**kwargs),
        "alternatives": [option("E6010", "SMAW", (None, None), (None, None))],
        "warnings": [
            {"code": "A", "severity": "precaucion", "text": "Exige un WPS calificado.",
             "confidence": "secundario", "source_ids": ["s1"]},
            {"code": "B", "severity": "critico", "text": "Las fuentes discrepan en el precalentamiento.",
             "confidence": "secundario", "source_ids": ["s1"]},
        ],
        "process_advice": [
            {"code": "C", "severity": "info", "text": "Limpiar 50 mm a cada lado.",
             "confidence": "practica_general", "source_ids": []},
        ],
        "disclaimer": "Esta recomendación es orientativa y no sustituye un WPS calificado.",
        "edition_caveat": "Los valores de AWS D1.1 provienen de una edición de ~1996-2000.",
        "sources": [{"id": "s1", "title": "Fuente de prueba", "url": "https://example.org/s1"}],
    }


OPTIONS = {
    "materials": [{"id": "astm_a36", "label": "ASTM A36"}, {"id": "aisi_4140", "label": "AISI 4140"}],
    "loads": [{"id": "estatica", "label": "Estática"}, {"id": "dinamica", "label": "Dinámica"},
              {"id": "estructural", "label": "Estructural"}],
    "contaminants": ["OXIDO", "ACEITE"],
    "thickness_max_mm": 300.0, "base_metal_temp_min_c": -80.0, "base_metal_temp_max_c": 150.0,
}

CRITERIA = {
    "standard": "AWS D1.1",
    "vgroove": {
        "angle_deg": {"minimum": 55.0, "maximum": 65.0, "unit": "°", "upper_inclusive": True},
        "root_gap_mm": {"minimum": 2.0, "maximum": 3.0, "unit": "mm", "upper_inclusive": True},
    },
    "contaminant": {
        "global_area_pct": {"minimum": None, "maximum": 2.0, "unit": "%", "upper_inclusive": False},
        "critical_area_pct": {"minimum": None, "maximum": 0.5, "unit": "%", "upper_inclusive": False},
    },
}

VGROOVE_OK = {"joint_id": "J-1", "measurement_id": "M-1", "verdict": "APROBADO", "cause": None,
              "fired_rules": [], "angle_deg": 60.0, "root_gap_mm": 2.5, "K_px_mm": 12.5}
VGROOVE_NO_MEDIBLE = {"joint_id": "J-1", "measurement_id": "M-2", "verdict": "NO MEDIBLE",
                      "cause": "Vértice del bisel no visible en el recuadro", "fired_rules": [],
                      "angle_deg": None, "root_gap_mm": None, "K_px_mm": None}


def detection(name, confidence=0.8, bbox=(10, 10, 60, 40), analysis=None):
    item = {"class_id": 1, "class_name": name, "confidence": confidence, "bbox": list(bbox)}
    if analysis:
        item["color_analysis"] = analysis
    return item


def inference(*detections, model="surface", backend="onnx"):
    return {"model": model, "backend": backend, "image_width": 200, "image_height": 100,
            "detections": list(detections)}


def color_analysis(verdict="OXIDO", agreement="CONTRADICHO", cause=None,
                   caveat="Evidencia de color únicamente; umbrales provisionales."):
    return {"verdict": verdict, "agreement": agreement, "cause": cause, "caveat": caveat,
            "pattern": None, "metrics": {"rust_fraction": 0.31, "valid_pixels": 900,
                                         "reference_available": True}}


class FakeApi:
    """Records calls; `down=True` makes every call fail like an unreachable host."""

    base_url = "http://fake-api:8000"

    def __init__(
        self,
        *,
        down: bool = False,
        criteria=CRITERIA,
        advisor_error: Optional[ApiError] = None,
        ficha_error: Optional[ApiError] = None,
    ):
        self.down, self.criteria, self.advisor_error = down, criteria, advisor_error
        self.ficha_error = ficha_error
        self.calls: List[tuple] = []

    def _guard(self, name: str, *args: Any) -> None:
        self.calls.append((name, *args))
        if self.down:
            raise ConnectionError("API inalcanzable (prueba)")

    def health(self) -> Dict[str, Any]:
        self._guard("health")
        return {"status": "ok", "workers": 1}

    def acceptance_criteria(self):
        self._guard("acceptance_criteria")
        if self.criteria is None:
            raise ApiError(404, "Not Found")
        return self.criteria

    def advisor_options(self):
        self._guard("advisor_options")
        return OPTIONS

    def recommend_preweld(self, **kwargs):
        self._guard("recommend_preweld", kwargs)
        if self.advisor_error:
            raise self.advisor_error
        if kwargs["material"] == "aisi_4140":
            return recommendation("aisi_4140", "AISI 4140", kwargs["thickness_mm"],
                                  designation="E10018-D2", amperage=(None, None), voltage=(None, None))
        return recommendation(thickness=kwargs["thickness_mm"])

    def list_patterns(self, material=None, lote=None):
        self._guard("list_patterns")
        return []

    def build_ficha(self, joint_id: str, context: Dict[str, Any]) -> bytes:
        self._guard("build_ficha", joint_id, context)
        if self.ficha_error:
            raise self.ficha_error
        return b"%PDF-1.7 fake"

    def ficha_url(self, joint_id: str) -> str:
        return f"http://localhost:8000/fichas/{joint_id}.pdf"
