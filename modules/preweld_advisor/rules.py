"""Input validation and assembly of the recommendation."""

from __future__ import annotations

import math
from dataclasses import fields, is_dataclass
from typing import Any, Iterator, Optional, Type, TypeVar

from . import catalog
from .advice import build_process_advice, build_warnings
from .catalog import CONTAMINANTS, MATERIALS, Family, Load, MaterialId
from .fillers import FILLERS
from .parameters import parameters_for
from .preheat import preheat_for
from .result import (
    D1_1_EDITION_CAVEAT,
    DISCLAIMER,
    ConsumableOption,
    Recommendation,
)
from .selection import Choice, select
from .sources import resolve

_E = TypeVar("_E")


def recommend(
    material: Any,
    load: Any,
    thickness_mm: Any,
    *,
    base_metal_temp_c: Any = None,
    low_temperature_service: Any = False,
    contaminant: Any = None,
    galvanized: Any = False,
) -> Recommendation:
    """Pre-weld advisory for one joint. Raises ``ValueError`` on invalid input.

    Advisory only: it never replaces a qualified WPS or the consumable's data
    sheet. Every number carries confidence and sources; missing data is ``None``
    with an explicit reason, never interpolated.
    """
    material_id = _enum(MaterialId, material, "Material")
    load_id = _enum(Load, load, "Carga de servicio")
    thickness = _thickness(thickness_mm)
    temperature = _base_temperature(base_metal_temp_c)
    low_temperature = _flag(low_temperature_service, "Servicio a baja temperatura")
    galvanised = _flag(galvanized, "Galvanizado")
    stain = _contaminant(contaminant)

    mat = MATERIALS[material_id]
    choices = select(mat, load_id, thickness, low_temperature)
    options = tuple(_option(c, mat, thickness, temperature) for c in choices)

    warnings = tuple(
        build_warnings(mat, load_id, thickness, temperature, low_temperature)
    )
    advice = tuple(
        build_process_advice(mat, load_id, temperature, stain, galvanised, options)
    )
    cited = set(_source_ids((options, warnings, advice)))

    return Recommendation(
        material_id=material_id.value,
        material_label=mat.label,
        load=load_id.value,
        thickness_mm=thickness,
        base_metal_temp_c=temperature,
        low_temperature_service=low_temperature,
        contaminant=stain,
        galvanized=galvanised,
        requires_qualified_wps=_requires_wps(mat.family, load_id),
        primary=options[0],
        alternatives=options[1:],
        warnings=warnings,
        process_advice=advice,
        disclaimer=DISCLAIMER,
        edition_caveat=D1_1_EDITION_CAVEAT if mat.family is Family.CARBON_STEEL else None,
        sources=resolve(cited),
    )


def _option(choice: Choice, material, thickness, temperature) -> ConsumableOption:
    filler = FILLERS[choice.designation]
    return ConsumableOption(
        designation=filler.designation,
        process=filler.process,
        low_hydrogen=filler.low_hydrogen,
        rationale=choice.rationale,
        confidence=choice.confidence,
        source_ids=choice.source_ids,
        parameters=parameters_for(filler, thickness),
        preheat=preheat_for(material, filler, thickness, temperature),
    )


def _requires_wps(family: Family, load: Load) -> bool:
    if family in (Family.QUENCHED_TEMPERED, Family.MEDIUM_CARBON, Family.LOW_ALLOY):
        return True
    # Cast iron under dynamic or structural load: brittle HAZ, qualified WPS needed.
    return family is Family.CAST_IRON and load is not Load.ESTATICA


def _source_ids(obj: Any) -> Iterator[str]:
    if is_dataclass(obj) and not isinstance(obj, type):
        for field in fields(obj):
            value = getattr(obj, field.name)
            if field.name == "source_ids":
                yield from value
            else:
                yield from _source_ids(value)
    elif isinstance(obj, (tuple, list)):
        for item in obj:
            yield from _source_ids(item)


# --- Validation (messages never echo the rejected value) ------------------------------


def _enum(enum_type: Type[_E], value: Any, label: str) -> _E:
    if isinstance(value, enum_type):
        return value
    if isinstance(value, str):
        try:
            return enum_type(value)
        except ValueError:
            pass
    allowed = ", ".join(member.value for member in enum_type)  # type: ignore[attr-defined]
    raise ValueError(f"{label} no válido; valores admitidos: {allowed}.")


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} debe ser un número.")
    try:
        number = float(value)
    except OverflowError:  # an integer beyond the float range
        number = math.inf
    if not math.isfinite(number):
        raise ValueError(f"{label} debe ser un número finito.")
    return number


def _thickness(value: Any) -> float:
    number = _number(value, "El espesor")
    if number <= 0:
        raise ValueError("El espesor debe ser mayor que 0 mm.")
    if number > catalog.MAX_THICKNESS_MM:
        raise ValueError(
            f"El espesor no puede superar {catalog.MAX_THICKNESS_MM:g} mm."
        )
    return number


def _base_temperature(value: Any) -> Optional[float]:
    if value is None:
        return None
    number = _number(value, "La temperatura del metal base")
    if not catalog.MIN_BASE_TEMP_C <= number <= catalog.MAX_BASE_TEMP_C:
        raise ValueError(
            "La temperatura del metal base debe estar entre "
            f"{catalog.MIN_BASE_TEMP_C:g} y {catalog.MAX_BASE_TEMP_C:g} °C."
        )
    return number


def _flag(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{label} debe ser verdadero o falso.")
    return value


def _contaminant(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str) and value in CONTAMINANTS:
        return value
    raise ValueError(
        f"Contaminante no válido; valores admitidos: {', '.join(CONTAMINANTS)}."
    )


__all__ = ["recommend"]
