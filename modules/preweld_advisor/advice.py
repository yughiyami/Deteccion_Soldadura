"""Warnings and ordered process advice.

Warnings are material/rule hazards (source discrepancies, WPS requirements);
process advice is the preparation and handling checklist. Both are lists of
:class:`AdviceItem` with confidence and sources.
"""

from __future__ import annotations

from typing import List, Optional, Sequence

from . import catalog
from .catalog import Family, Load, Material
from .result import AdviceItem, ConsumableOption, Severity
from .sources import SRC_DOC, SRC_PRACTICE, Confidence

_STEELS = {
    Family.CARBON_STEEL,
    Family.QUENCHED_TEMPERED,
    Family.MEDIUM_CARBON,
    Family.LOW_ALLOY,
}


_INTERPASS_SOURCE = {
    Family.ALUMINIUM: "hobart_al_preheat",
    Family.STAINLESS: "twi_austenitic",
    Family.QUENCHED_TEMPERED: "fabricator_a514",
}


def _item(code, severity, text, confidence, *source_ids) -> AdviceItem:
    return AdviceItem(code, severity, text, confidence, tuple(source_ids))


# --- Warnings -----------------------------------------------------------------------


def build_warnings(
    material: Material,
    load: Load,
    thickness_mm: float,
    base_metal_temp_c: Optional[float],
    low_temperature_service: bool,
) -> List[AdviceItem]:
    family = material.family
    out: List[AdviceItem] = []

    if family is Family.QUENCHED_TEMPERED:
        out.append(
            _item(
                "A514_NO_PRECALIFICADO",
                Severity.PRECAUCION,
                "El A514 (templado y revenido) no está precalificado en AWS D1.1: "
                "se requiere un WPS calificado.",
                Confidence.SECUNDARIO,
                "fabricator_a514",
            )
        )
        if thickness_mm > catalog.A514_MAX_THICKNESS_MM:
            out.append(
                _item(
                    "A514_ESPESOR_FUERA_DE_TABLA",
                    Severity.CRITICO,
                    f"Espesor mayor de {catalog.A514_MAX_THICKNESS_MM:g} mm: la fuente "
                    "no da temperatura de precalentamiento; sin dato verificado, usar "
                    "el WPS calificado.",
                    Confidence.SECUNDARIO,
                    "fabricator_a514",
                )
            )
    if family in (Family.MEDIUM_CARBON, Family.LOW_ALLOY):
        out.append(
            _item(
                "WPS_CALIFICADO_REQUERIDO",
                Severity.PRECAUCION,
                f"{material.label}: acero de medio carbono o baja aleación; exige un "
                "WPS calificado.",
                Confidence.SECUNDARIO,
                SRC_DOC,
            )
        )
    if material.id.value == "aisi_4140":
        low, high = catalog.AISI_4140_ALT_PREHEAT_C
        out.append(
            _item(
                "PRECALENTAMIENTO_DISCREPANTE",
                Severity.CRITICO,
                "Las fuentes discrepan en el precalentamiento del AISI 4140: Kobelco "
                f"indica un mínimo de {catalog.AISI_4140_PREHEAT_MIN_C:g} °C y The "
                f"Fabricator indica {low:g}-{high:g} °C. Se muestra el valor "
                "conservador; defina la temperatura en el WPS calificado.",
                Confidence.SECUNDARIO,
                "kobelco_medium_carbon",
                "fabricator_heat_treatable",
            )
        )
    if material.id.value == "al_5083":
        out.append(
            _item(
                "EVITAR_ER4043_5083",
                Severity.PRECAUCION,
                "No usar ER4043 en aluminio 5083; usar ER5183 o ER5356.",
                Confidence.SECUNDARIO,
                SRC_DOC,
            )
        )
    if family is Family.CAST_IRON:
        out.append(
            _item(
                "PRECALENTAMIENTO_DISCREPANTE",
                Severity.PRECAUCION,
                "Las fuentes discrepan en el precalentamiento de la fundición gris: "
                f"TWI indica temperatura ambiente hasta {catalog.CAST_IRON_ROOM_TEMP_MAX_MM:g} mm "
                f"y {catalog.CAST_IRON_PREHEAT_C[0]:g}-{catalog.CAST_IRON_PREHEAT_C[1]:g} °C "
                f"en mayor espesor; ESAB admite soldadura en frío o a unos "
                f"{catalog.CAST_IRON_ESAB_PREHEAT_C:g} °C. Se muestra el valor de TWI.",
                Confidence.VERIFICADO,
                "twi_grey_cast_iron",
                "esab_ok_92_18",
            )
        )
        if load is not Load.ESTATICA:
            out.append(
                _item(
                    "FUNDICION_CARGA_DINAMICA",
                    Severity.CRITICO,
                    "Fundición gris con carga dinámica o estructural: la zona soldada "
                    "es frágil y propensa a fisurarse. Se requiere un WPS calificado y "
                    "la revisión de un ingeniero de soldadura.",
                    Confidence.PRACTICA_GENERAL,
                    SRC_PRACTICE,
                )
            )
    if low_temperature_service and family is not Family.CARBON_STEEL:
        out.append(
            _item(
                "SERVICIO_BAJA_TEMPERATURA_SIN_DATO",
                Severity.PRECAUCION,
                "Servicio a baja temperatura: sin dato verificado de consumible para "
                f"{material.label}; usar el WPS calificado.",
                Confidence.PRACTICA_GENERAL,
                SRC_PRACTICE,
            )
        )
    if base_metal_temp_c is not None and base_metal_temp_c < catalog.D1_1_COLD_BASE_THRESHOLD_C:
        table_applies = (
            family is Family.CARBON_STEEL and thickness_mm >= catalog.D1_1_MIN_THICKNESS_MM
        )
        if not table_applies:
            out.append(
                _item(
                    "METAL_BASE_FRIO_SIN_DATO",
                    Severity.PRECAUCION,
                    "Metal base por debajo de 0 °C: sin dato verificado para este caso; "
                    "llevarlo a temperatura ambiente antes de soldar y seguir el WPS.",
                    Confidence.PRACTICA_GENERAL,
                    SRC_PRACTICE,
                )
            )
    limit = catalog.INTERPASS_MAX_BY_FAMILY.get(family)
    if base_metal_temp_c is not None and limit is not None and base_metal_temp_c > limit:
        out.append(
            _item(
                "TEMPERATURA_ENTRE_PASADAS_EXCEDIDA",
                Severity.CRITICO,
                f"El metal base está a {base_metal_temp_c:g} °C, por encima de la "
                f"temperatura máxima entre pasadas de {limit:g} °C para {material.label}: "
                "dejar enfriar por debajo de ese valor antes de soldar.",
                Confidence.SECUNDARIO,
                _INTERPASS_SOURCE[family],
            )
        )
    return out


# --- Process advice -----------------------------------------------------------------


def build_process_advice(
    material: Material,
    load: Load,
    base_metal_temp_c: Optional[float],
    contaminant: Optional[str],
    galvanized: bool,
    options: Sequence[ConsumableOption],
) -> List[AdviceItem]:
    family = material.family
    designations = {o.designation for o in options}
    out: List[AdviceItem] = []

    # Contaminant first: the order of cleaning steps is itself the safety content.
    if contaminant == "ACEITE":
        out.append(
            _item(
                "LIMPIEZA_ACEITE",
                Severity.CRITICO,
                "Aceite detectado: desengrasar con un solvente aprobado (acetona, "
                "alcoholes o MEK) ANTES de cepillar o amolar, para no esparcir el "
                "aceite sobre el metal; después, limpieza mecánica.",
                Confidence.PRACTICA_GENERAL,
                "lanl_d1_1_procedure",
                SRC_PRACTICE,
            )
        )
    elif contaminant == "OXIDO":
        out.append(
            _item(
                "LIMPIEZA_OXIDO",
                Severity.CRITICO,
                "Óxido detectado: limpieza mecánica profunda (amolado o cepillado) "
                "hasta llegar a metal brillante.",
                Confidence.PRACTICA_GENERAL,
                SRC_PRACTICE,
            )
        )

    out.append(
        _item(
            "LIMPIEZA_ZONA",
            Severity.CRITICO if contaminant else Severity.INFO,
            "Limpiar al menos 50 mm a cada lado de la junta: óxido suelto, humedad, "
            "aceite y pintura.",
            Confidence.SECUNDARIO,
            "cwi_clause7",
        )
    )
    out.append(
        _item(
            "SIN_SOLVENTES_CLORADOS",
            Severity.PRECAUCION,
            "No usar solventes clorados: la radiación del arco los descompone en "
            "fosgeno. Alternativas aprobadas: acetona, alcoholes o MEK.",
            Confidence.SECUNDARIO,
            "wac_296_24_71521",
            "lanl_d1_1_procedure",
        )
    )
    if family in (Family.STAINLESS, Family.ALUMINIUM):
        out.append(
            _item(
                "CEPILLO_EXCLUSIVO",
                Severity.PRECAUCION,
                "Usar un cepillo exclusivo de acero inoxidable, no compartido con "
                "acero al carbono."
                + (
                    " En aluminio, retirar la capa de óxido antes de soldar."
                    if family is Family.ALUMINIUM
                    else ""
                ),
                Confidence.PRACTICA_GENERAL,
                SRC_PRACTICE,
            )
        )
    if galvanized:
        out.append(
            _item(
                "GALVANIZADO",
                Severity.PRECAUCION,
                "El galvanizado genera humos de óxido de zinc: retirarlo de la zona de "
                "soldadura y usar extracción localizada.",
                Confidence.SECUNDARIO,
                SRC_DOC,
            )
        )
    if family is Family.CARBON_STEEL and base_metal_temp_c is None:
        out.append(
            _item(
                "PRECALENTAMIENTO_METAL_BASE_FRIO",
                Severity.PRECAUCION,
                "Temperatura del metal base no informada: con metal base por debajo "
                f"de 0 °C hay que calentarlo a {catalog.D1_1_COLD_BASE_MIN_C:g} °C como "
                "mínimo y mantenerlo durante la soldadura.",
                Confidence.VERIFICADO,
                "ufc_3_320_01a",
            )
        )

    low_hydrogen = [o for o in options if o.low_hydrogen]
    if low_hydrogen:
        out.append(_storage_advice(designations, low_hydrogen))
    if "E6010" in designations:
        out.append(
            _item(
                "E6010_SIN_REACONDICIONAR",
                Severity.INFO,
                "Los electrodos E6010 (celulósicos) no se reacondicionan: no secarlos "
                "en horno.",
                Confidence.VERIFICADO,
                "lincoln_mc22_140",
            )
        )
    if load is Load.DINAMICA and family in _STEELS:
        out.append(
            _item(
                "CARGA_DINAMICA_BAJO_HIDROGENO",
                Severity.INFO,
                "Carga dinámica: se prefiere un consumible de bajo hidrógeno, que "
                "reduce el riesgo de fisuración por hidrógeno en trabajo crítico.",
                Confidence.VERIFICADO,
                "twi_hydrogen_cracking",
            )
        )
    if family is Family.CAST_IRON:
        out.append(
            _item(
                "FUNDICION_TECNICA",
                Severity.PRECAUCION,
                "Fundición gris: depositar cordones cortos, martillar cada cordón "
                "(peening) y dejar enfriar lentamente.",
                Confidence.PRACTICA_GENERAL,
                SRC_PRACTICE,
            )
        )
    return out


def _storage_advice(designations, low_hydrogen) -> AdviceItem:
    if designations & {"E7018", "E7018-1"}:
        text = (
            "Electrodos de bajo hidrógeno: mantenerlos en horno a 120-150 °C una vez "
            "abierta la lata y reacondicionarlos a 340-400 °C durante 1 h (Lincoln, "
            "para E7018). Hobart indica 302 °C: seguir al fabricante."
        )
        if any(o.designation not in ("E7018", "E7018-1") for o in low_hydrogen):
            text += (
                " Para los demás electrodos de bajo hidrógeno, seguir la ficha del "
                "fabricante."
            )
        return _item(
            "BAJO_HIDROGENO_ALMACENAMIENTO",
            Severity.PRECAUCION,
            text,
            Confidence.VERIFICADO,
            "lincoln_mc22_140",
            SRC_DOC,
        )
    return _item(
        "BAJO_HIDROGENO_ALMACENAMIENTO",
        Severity.PRECAUCION,
        "Electrodos de bajo hidrógeno: almacenarlos y reacondicionarlos según la "
        "ficha del fabricante; sin dato verificado de temperaturas para este "
        "electrodo.",
        Confidence.PRACTICA_GENERAL,
        SRC_PRACTICE,
    )


__all__ = ["build_process_advice", "build_warnings"]
