"""Preheat and interpass advice, computed per consumable option.

D1.1 categories differ (A: SMAW without low hydrogen; B: low hydrogen, GMAW),
so a single preheat per material would be wrong for one of the two.
"""

from __future__ import annotations

from typing import Optional

from . import catalog
from .catalog import Family, Material
from .fillers import Filler
from .result import NO_DATA_REASON, Measure, PreheatAdvice
from .sources import SRC_DOC, Confidence

_C = "°C"
_NO_DATA = Measure.unavailable(_C)
_NOT_REQUIRED_D1_1_REASON = (
    "No requiere precalentamiento según AWS D1.1 para este espesor y categoría."
)


def preheat_for(
    material: Material,
    filler: Filler,
    thickness_mm: float,
    base_metal_temp_c: Optional[float],
) -> PreheatAdvice:
    family = material.family
    if family is Family.CARBON_STEEL:
        return _carbon_steel(material, filler, thickness_mm, base_metal_temp_c)
    if family is Family.QUENCHED_TEMPERED:
        return _a514(thickness_mm)
    if family is Family.MEDIUM_CARBON:
        return _single_minimum(
            catalog.AISI_1045_PREHEAT_MIN_C,
            Confidence.VERIFICADO,
            ("kobelco_medium_carbon",),
            "Mínimo según Kobelco; la fuente no da temperatura entre pasadas.",
        )
    if family is Family.LOW_ALLOY:
        low, high = catalog.AISI_4140_ALT_PREHEAT_C
        return _single_minimum(
            catalog.AISI_4140_PREHEAT_MIN_C,
            Confidence.SECUNDARIO,  # the sources disagree: not a verified value
            ("kobelco_medium_carbon",),
            "Las fuentes discrepan; se muestra el valor conservador de Kobelco. "
            f"The Fabricator indica {low:g}-{high:g} °C.",
            extra_sources=("fabricator_heat_treatable",),
        )
    if family is Family.STAINLESS:
        return _stainless()
    if family is Family.ALUMINIUM:
        return _aluminium()
    return _cast_iron(thickness_mm)


# --- Carbon steels (D1.1 table) ----------------------------------------------------


def _carbon_steel(material, filler, thickness_mm, base_metal_temp_c) -> PreheatAdvice:
    category = filler.d1_1_category
    by_analogy = material.d1_1_by_analogy
    confidence = Confidence.SECUNDARIO if by_analogy else Confidence.VERIFICADO
    source_ids = ("ufc_3_320_01a", SRC_DOC) if by_analogy else ("ufc_3_320_01a",)
    notes = []
    if by_analogy:
        notes.append(
            f"{material.label} no figura en la tabla consultada: se usa la fila de "
            "A53 Gr. B por analogía (dato secundario)."
        )

    if thickness_mm < catalog.D1_1_MIN_THICKNESS_MM:
        notes.append(
            f"La tabla de D1.1 cubre desde {catalog.D1_1_MIN_THICKNESS_MM:g} mm; "
            "por debajo de ese espesor no aplica y no se extrapola."
        )
        return PreheatAdvice(
            status="sin_dato",
            minimum_c=Measure.unavailable(
                _C,
                f"Espesor menor de {catalog.D1_1_MIN_THICKNESS_MM:g} mm: la tabla de "
                f"D1.1 no aplica; {NO_DATA_REASON}",
            ),
            interpass_max_c=_NO_DATA,
            category=category,
            notes=tuple(notes),
        )

    row = next(
        r
        for r in catalog.D1_1_TABLE
        if r.upper_mm is None or thickness_mm <= r.upper_mm
    )
    table_value = row.cat_a_c if category == "A" else row.cat_b_c
    value = table_value
    note = f"Valor de la tabla de D1.1, categoría {category}, espesor {row.band} mm."
    cold = (
        base_metal_temp_c is not None
        and base_metal_temp_c < catalog.D1_1_COLD_BASE_THRESHOLD_C
    )
    if cold:
        value = max(catalog.D1_1_COLD_BASE_MIN_C, table_value)
        note = (
            f"Metal base a {base_metal_temp_c:g} °C (por debajo de 0 °C): el mínimo "
            f"es el mayor entre {catalog.D1_1_COLD_BASE_MIN_C:g} °C y el valor de la "
            f"tabla ({table_value:g} °C); mantenerlo durante la soldadura."
        )
    if value > 0:
        minimum_c = Measure(
            unit=_C,
            minimum=value,
            confidence=confidence,
            source_ids=source_ids,
            note=note,
        )
        status = "requerido"
    else:
        # 0 °C is not a preheat value: the table says none is needed. Keep the
        # table's confidence and sources on the null Measure, with the reason.
        minimum_c = Measure.unavailable(
            _C,
            _NOT_REQUIRED_D1_1_REASON,
            confidence=confidence,
            source_ids=source_ids,
            note=note,
        )
        status = "no_requerido"
    return PreheatAdvice(
        status=status,
        minimum_c=minimum_c,
        interpass_max_c=_NO_DATA,
        category=category,
        band=row.band,
        notes=tuple(notes),
    )


# --- Other materials ---------------------------------------------------------------


def _a514(thickness_mm) -> PreheatAdvice:
    interpass = Measure(
        unit=_C,
        maximum=catalog.A514_INTERPASS_MAX_C,
        confidence=Confidence.SECUNDARIO,
        source_ids=("fabricator_a514",),
    )
    if thickness_mm > catalog.A514_MAX_THICKNESS_MM:
        return PreheatAdvice(
            status="sin_dato",
            minimum_c=Measure.unavailable(
                _C,
                f"Espesor mayor de {catalog.A514_MAX_THICKNESS_MM:g} mm: {NO_DATA_REASON}",
            ),
            interpass_max_c=interpass,
        )
    bands = ("<=19", ">19 to 38", ">38 to 63.5")  # one per A514 step
    for index, (upper, value) in enumerate(catalog.A514_PREHEAT_STEPS):
        if thickness_mm <= upper:
            return PreheatAdvice(
                status="requerido",
                minimum_c=Measure(
                    unit=_C,
                    minimum=value,
                    confidence=Confidence.SECUNDARIO,
                    source_ids=("fabricator_a514",),
                ),
                interpass_max_c=interpass,
                band=bands[index],
            )
    raise AssertionError("unreachable: thickness above the last A514 step handled above")


def _single_minimum(value, confidence, source_ids, note, extra_sources=()) -> PreheatAdvice:
    return PreheatAdvice(
        status="requerido",
        minimum_c=Measure(
            unit=_C,
            minimum=value,
            confidence=confidence,
            source_ids=source_ids + tuple(extra_sources),
            note=note,
        ),
        interpass_max_c=_NO_DATA,
    )


def _stainless() -> PreheatAdvice:
    source = ("twi_austenitic",)
    return PreheatAdvice(
        status="no_requerido",
        minimum_c=Measure.unavailable(
            _C,
            "No requiere precalentamiento.",
            confidence=Confidence.SECUNDARIO,
            source_ids=source,
        ),
        interpass_max_c=Measure(
            unit=_C,
            maximum=catalog.STAINLESS_INTERPASS_MAX_C,
            confidence=Confidence.SECUNDARIO,
            source_ids=source,
        ),
    )


def _aluminium() -> PreheatAdvice:
    source = ("hobart_al_preheat",)
    return PreheatAdvice(
        status="no_requerido",
        minimum_c=Measure.unavailable(
            _C,
            "No requiere precalentamiento.",
            confidence=Confidence.SECUNDARIO,
            source_ids=source,
        ),
        interpass_max_c=Measure(
            unit=_C,
            maximum=catalog.ALUMINIUM_LIMIT_C,
            confidence=Confidence.SECUNDARIO,
            source_ids=source,
        ),
        application_max_c=Measure(
            unit=_C,
            maximum=catalog.ALUMINIUM_LIMIT_C,
            confidence=Confidence.SECUNDARIO,
            source_ids=source,
            note="Solo si se aplica precalentamiento.",
        ),
        application_max_minutes=Measure(
            unit="min",
            maximum=catalog.ALUMINIUM_LIMIT_MINUTES,
            confidence=Confidence.SECUNDARIO,
            source_ids=source,
            note="Tiempo máximo a esa temperatura.",
        ),
    )


def _cast_iron(thickness_mm) -> PreheatAdvice:
    source = ("twi_grey_cast_iron",)
    if thickness_mm <= catalog.CAST_IRON_ROOM_TEMP_MAX_MM:
        return PreheatAdvice(
            status="ambiente",
            minimum_c=Measure.unavailable(
                _C,
                f"Hasta {catalog.CAST_IRON_ROOM_TEMP_MAX_MM:g} mm se suelda a "
                "temperatura ambiente, sin precalentamiento.",
                confidence=Confidence.VERIFICADO,
                source_ids=source,
            ),
            interpass_max_c=_NO_DATA,
        )
    low, high = catalog.CAST_IRON_PREHEAT_C
    return PreheatAdvice(
        status="requerido",
        minimum_c=Measure(
            unit=_C,
            minimum=low,
            maximum=high,
            confidence=Confidence.VERIFICADO,
            source_ids=source,
            note=(
                "Las fuentes discrepan: ESAB admite soldadura en frío o a unos "
                f"{catalog.CAST_IRON_ESAB_PREHEAT_C:g} °C."
            ),
        ),
        interpass_max_c=_NO_DATA,
    )


__all__ = ["preheat_for"]
