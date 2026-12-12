"""Consumable selection: which filler, in which order, and why."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from .catalog import (
    A514_MAX_THICKNESS_MM,
    E6013_MAX_THICKNESS_MM,
    LOAD_LABELS,
    Family,
    Load,
    Material,
)
from .sources import SRC_DOC, SRC_PRACTICE, Confidence


@dataclass(frozen=True)
class Choice:
    designation: str
    rationale: str
    confidence: Confidence
    source_ids: Tuple[str, ...]


def _choice(designation, rationale, confidence, *source_ids) -> Choice:
    return Choice(designation, rationale, confidence, tuple(source_ids))


def select(
    material: Material, load: Load, thickness_mm: float, low_temperature_service: bool
) -> Tuple[Choice, ...]:
    """Primary choice first, then alternatives in presentation order."""
    family = material.family
    if family is Family.CARBON_STEEL:
        return _carbon_steel(material, load, thickness_mm, low_temperature_service)
    if family is Family.QUENCHED_TEMPERED:
        return _a514(thickness_mm)
    if family is Family.MEDIUM_CARBON:
        return _medium_alloy(load, "E100XX", "kobelco_medium_carbon")
    if family is Family.LOW_ALLOY:
        return _medium_alloy(load, "E10018-D2", "fabricator_heat_treatable")
    if family is Family.STAINLESS:
        return _stainless(material)
    if family is Family.ALUMINIUM:
        return _aluminium(material, load)
    return _cast_iron(load)


# --- Carbon steels -----------------------------------------------------------------


def _carbon_steel(material, load, thickness_mm, low_temperature_service):
    static = load is Load.ESTATICA
    thin_static = (
        static and material.d1_1_category_a and thickness_mm <= E6013_MAX_THICKNESS_MM
    )
    offer_e6010 = static and material.d1_1_category_a and not low_temperature_service
    choices: List[Choice] = []

    if low_temperature_service:
        choices.append(
            _choice(
                "E7018-1",
                "Servicio a baja temperatura: E7018-1, de bajo hidrógeno, con 100 J "
                "de energía de impacto a −45 °C según la ficha ESAB.",
                Confidence.VERIFICADO,
                "esab_7018_1_prime",
            )
        )
    elif thin_static:
        choices.append(
            _choice(
                "E6013",
                f"Carga estática y espesor de hasta {E6013_MAX_THICKNESS_MM:g} mm en "
                f"{material.label}: electrodo rutílico sin bajo hidrógeno (categoría A "
                "de AWS D1.1). El corte de espesor es criterio de oficio.",
                Confidence.PRACTICA_GENERAL,
                "ufc_3_320_01a",
                SRC_PRACTICE,
            )
        )
        choices.append(
            _choice(
                "E7018",
                "Alternativa de bajo hidrógeno (categoría B de AWS D1.1); preferible "
                "si el servicio es crítico o hay dudas sobre la carga.",
                Confidence.VERIFICADO,
                "twi_hydrogen_cracking",
            )
        )
    else:
        choices.append(_e7018_primary(material, load))

    if offer_e6010:
        choices.append(
            _choice(
                "E6010",
                "Electrodo celulósico, solo con carga estática en A36 o A53 Gr. B "
                "(categoría A de AWS D1.1).",
                Confidence.PRACTICA_GENERAL,
                "ufc_3_320_01a",
                SRC_PRACTICE,
            )
        )
    gmaw_note = (
        " Sin dato verificado de tenacidad a baja temperatura para este alambre: "
        "el E7018-1 es el único consumible verificado para ese servicio."
        if low_temperature_service
        else ""
    )
    choices.append(
        _choice(
            "ER70S-6",
            "Alternativa GMAW con alambre sólido ER70S-6 (categoría B de AWS D1.1)."
            + gmaw_note,
            Confidence.PRACTICA_GENERAL,
            "ufc_3_320_01a",
            "lincoln_superarc_l56",
            SRC_PRACTICE,
        )
    )
    return tuple(choices)


def _e7018_primary(material, load) -> Choice:
    if load is not Load.ESTATICA:
        return _choice(
            "E7018",
            f"Carga {LOAD_LABELS[load].lower()}: electrodo de bajo hidrógeno, recomendado para "
            "trabajo crítico.",
            Confidence.VERIFICADO,
            "twi_hydrogen_cracking",
        )
    if material.d1_1_by_analogy:
        return _choice(
            "E7018",
            f"{material.label} no figura en la tabla consultada para electrodos sin "
            "bajo hidrógeno: no hay dato verificado para E6010 ni E6013; se usa "
            "bajo hidrógeno (categoría B).",
            Confidence.SECUNDARIO,
            "ufc_3_320_01a",
            SRC_DOC,
        )
    if not material.d1_1_category_a:
        return _choice(
            "E7018",
            f"{material.label} no figura en la categoría A de AWS D1.1: no "
            "corresponde E6010 ni E6013; se usa bajo hidrógeno (categoría B).",
            Confidence.VERIFICADO,
            "ufc_3_320_01a",
        )
    return _choice(
        "E7018",
        f"Espesor mayor de {E6013_MAX_THICKNESS_MM:g} mm: electrodo de bajo "
        "hidrógeno (categoría B de AWS D1.1). El corte de espesor es criterio de "
        "oficio.",
        Confidence.PRACTICA_GENERAL,
        "twi_hydrogen_cracking",
        SRC_PRACTICE,
    )


# --- Other steels ------------------------------------------------------------------


def _a514(thickness_mm):
    designation = "E11018M" if thickness_mm <= A514_MAX_THICKNESS_MM else "E10018M"
    return (
        _choice(
            designation,
            f"A514: E11018M hasta {A514_MAX_THICKNESS_MM:g} mm y E10018M por "
            "encima; bajo hidrógeno. No está precalificado en AWS D1.1.",
            Confidence.SECUNDARIO,
            "fabricator_a514",
        ),
    )


def _medium_alloy(load, strength_filler, source_id) -> Tuple[Choice, ...]:
    simple = _choice(
        "E7018",
        "Unión simple: E7018 de bajo hidrógeno.",
        Confidence.SECUNDARIO,
        source_id,
    )
    strong = _choice(
        strength_filler,
        f"Resistencia cercana a la del metal base: {strength_filler} de bajo "
        "hidrógeno.",
        Confidence.SECUNDARIO,
        source_id,
    )
    return (simple, strong) if load is Load.ESTATICA else (strong, simple)


# --- Stainless, aluminium, cast iron -----------------------------------------------


def _stainless(material):
    grade = "308L" if material.id.value == "ss_304l" else "316L"
    return (
        _choice(
            f"E{grade}",
            f"Electrodo revestido E{grade} para {material.label}.",
            Confidence.SECUNDARIO,
            SRC_DOC,
        ),
        _choice(
            f"ER{grade}",
            f"Alternativa GMAW con alambre ER{grade}; no hay parámetros GMAW "
            "verificados para este alambre.",
            Confidence.SECUNDARIO,
            SRC_DOC,
        ),
    )


def _aluminium(material, load):
    if material.id.value == "al_5083":
        return (
            _choice(
                "ER5183",
                "Aluminio 5083: ER5183, o ER5356 como alternativa. No usar ER4043.",
                Confidence.SECUNDARIO,
                SRC_DOC,
            ),
            _choice(
                "ER5356",
                "Alternativa para 5083.",
                Confidence.SECUNDARIO,
                SRC_DOC,
            ),
        )
    strong = _choice(
        "ER5356",
        "ER5356: más resistente y dúctil.",
        Confidence.SECUNDARIO,
        SRC_DOC,
    )
    crack_tolerant = _choice(
        "ER4043",
        "ER4043: menos sensible a la fisuración.",
        Confidence.SECUNDARIO,
        SRC_DOC,
    )
    return (crack_tolerant, strong) if load is Load.ESTATICA else (strong, crack_tolerant)


def _cast_iron(load):
    stronger = _choice(
        "ENiFe-CI",
        "ENiFe-CI: depósito más resistente.",
        Confidence.VERIFICADO,
        "esab_ok_92_18",
    )
    machinable = _choice(
        "ENi-CI",
        "ENi-CI: depósito más mecanizable.",
        Confidence.VERIFICADO,
        "esab_ok_92_18",
    )
    return (machinable, stronger) if load is Load.ESTATICA else (stronger, machinable)


__all__ = ["Choice", "select"]
