"""Electrical parameters and diameter per consumable option.

Values come only from `electrical.py`. When the table has no row, the answer is
a null with the standard reason; a nearby row is used only when it is declared
in the notes (fallback diameter, nearest Hobart thickness), never silently.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from . import catalog, electrical
from .electrical import HobartRow, SmawData, SmawRow
from .fillers import Filler
from .result import NO_DATA_REASON, Measure, WeldParameters
from .sources import SOURCES, SRC_PRACTICE, Confidence, weakest

_A, _V, _MM = "A", "V", "mm"

_VENDOR_VARIANCE = (
    "Los rangos varían entre fabricantes; siempre prevalece la ficha del "
    "electrodo que se va a usar."
)
_E7018_VARIANCE = (
    "Lincoln Conarc 49C, por ejemplo, indica 80-130 A para E7018 de 3.2 mm. "
    + _VENDOR_VARIANCE
)

_PRACTICE_CAP_NOTE = (
    "Confianza limitada a práctica general: {why}; los valores son de la ficha {source}."
)


def _capped(
    unit: str,
    minimum: float,
    maximum: float,
    *,
    row_confidence: Confidence,
    row_source_ids: Tuple[str, ...],
    selection_confidence: Confidence,
    selection_source_ids: Tuple[str, ...],
    cap_note: str,
    typical: bool = False,
) -> Measure:
    """A tabulated value no more reliable than the rule that chose its row.

    The ceiling is the weakest of the table's own confidence and the confidence
    of how the wire, transfer or diameter was picked. When the selection is what
    lowers it, its sources are cited and ``cap_note`` is visible on the Measure.
    """
    confidence = weakest(row_confidence, selection_confidence)
    capped = confidence is not row_confidence
    return Measure(
        unit=unit,
        minimum=minimum,
        maximum=maximum,
        typical=typical,
        confidence=confidence,
        source_ids=row_source_ids
        + (tuple(s for s in selection_source_ids if s not in row_source_ids) if capped else ()),
        note=cap_note if capped else None,
    )


#: Hobart columns by filler alloy series.
_HOBART_4XXX = {"ER4043"}
_HOBART_5XXX = {"ER5356", "ER5183"}


def parameters_for(filler: Filler, thickness_mm: float) -> WeldParameters:
    designation = filler.designation
    if designation in electrical.SMAW:
        return _smaw(electrical.SMAW[designation], designation, thickness_mm)
    if designation == "ER70S-6":
        return _er70s6(thickness_mm)
    if designation in _HOBART_4XXX | _HOBART_5XXX:
        return _aluminium(designation, thickness_mm)
    return _without_data(filler, thickness_mm)


# --- SMAW -------------------------------------------------------------------------


def _target_diameter(thickness_mm: float) -> float:
    small, large = catalog.SMAW_DIAMETER_SMALL_BELOW_MM, catalog.SMAW_DIAMETER_LARGE_ABOVE_MM
    sizes = catalog.SMAW_DIAMETERS
    if thickness_mm < small:
        return sizes[0]
    if thickness_mm <= large:
        return sizes[1]
    return sizes[2]


def _diameter_measure(diameter: float, *, fallback: bool = False) -> Measure:
    note = "Corresponde a la columna de 2.4-2.5 mm." if diameter == 2.4 else None
    if fallback:
        return Measure(
            unit=_MM,
            minimum=diameter,
            maximum=diameter,
            confidence=Confidence.PRACTICA_GENERAL,
            source_ids=("weldguru", SRC_PRACTICE),
            note=note,
        )
    return Measure(
        unit=_MM,
        minimum=diameter,
        maximum=diameter,
        confidence=Confidence.SECUNDARIO,
        source_ids=("weldguru",),
        note=note,
    )


def _source_title(source_id: str) -> str:
    return SOURCES[source_id].title.split(",")[0].split(" (")[0]


def _smaw(data: SmawData, designation: str, thickness_mm: float) -> WeldParameters:
    target = _target_diameter(thickness_mm)
    by_diameter = {row.diameter_mm: row for row in data.rows}
    notes: List[str] = []
    fallback = target not in by_diameter
    if fallback:
        used = max(by_diameter)
        notes.append(
            f"{designation} de {target:.1f} mm: sin dato verificado. Se usan los "
            f"valores de {used:.1f} mm, el mayor diámetro con dato."
        )
    else:
        used = target
    row: SmawRow = by_diameter[used]

    # The row is only as reliable as the diameter rule that picked it: a
    # fallback to another diameter's data is trade practice, not a table row.
    selection = Confidence.PRACTICA_GENERAL if fallback else Confidence.VERIFICADO
    why = (
        f"se usan los datos de {used:.1f} mm porque {target:.1f} mm no tiene dato "
        "verificado (criterio de oficio)"
        if fallback
        else ""
    )
    amperage = _capped(
        _A,
        row.amps[0],
        row.amps[1],
        row_confidence=Confidence.VERIFICADO,
        row_source_ids=(data.amp_source_id,),
        selection_confidence=selection,
        selection_source_ids=(SRC_PRACTICE,),
        cap_note=_PRACTICE_CAP_NOTE.format(why=why, source=_source_title(data.amp_source_id)),
    )
    voltage = _capped(
        _V,
        row.volts[0],
        row.volts[1],
        typical=row.volts_typical,
        row_confidence=Confidence.VERIFICADO,
        row_source_ids=data.volt_source_ids,
        selection_confidence=selection,
        selection_source_ids=(SRC_PRACTICE,),
        cap_note=_PRACTICE_CAP_NOTE.format(why=why, source=_source_title(data.volt_source_ids[0])),
    )

    if data.volt_basis_mm is not None and used != data.volt_basis_mm:
        notes.append(
            f"El voltaje de la guía UFGS corresponde a {data.volt_basis_mm:.1f} mm; "
            "en otros diámetros puede variar ±2 V."
        )
    if fallback:
        notes.append(
            "Amperaje y voltaje con confianza de práctica general: corresponden "
            f"al diámetro de {used:.1f} mm, no al de {target:.1f} mm."
        )
    if row.volts_vendor_nominal is not None:
        notes.append(
            f"Voltaje: {row.volts[0]:g}-{row.volts[1]:g} V es el de la guía UFGS del "
            "Cuerpo de Ingenieros de EE. UU. Aparte, el valor nominal de "
            f"{data.vendor_nominal_label} (ESAB) es {row.volts_vendor_nominal:g} V "
            f"para {used:.1f} mm; es otra fuente y no forma parte del rango."
        )
    if designation in ("E7018", "E7018-1"):
        notes.append(_E7018_VARIANCE)
    else:
        notes.append(_VENDOR_VARIANCE)

    return WeldParameters(
        diameter_mm=_diameter_measure(used, fallback=fallback),
        amperage_a=amperage,
        voltage_v=voltage,
        current=data.current,
        notes=tuple(notes),
    )


# --- GMAW, carbon steel -------------------------------------------------------------


def _er70s6(thickness_mm: float) -> WeldParameters:
    # Thickness cuts are trade practice (the table is by wire, not by thickness).
    if thickness_mm <= 3.2:
        wire, transfer = 0.8, "cortocircuito"
    elif thickness_mm <= 6.4:
        wire, transfer = 0.9, "cortocircuito"
    else:
        wire, transfer = 1.2, "spray"
    row = next(
        r for r in electrical.ER70S6_ROWS if r.wire_mm == wire and r.transfer == transfer
    )
    source = (electrical.ER70S6_SOURCE_ID,)
    why = (
        f"el alambre de {wire:g} mm y la transferencia en {transfer} se eligen por "
        "espesor, criterio de oficio"
    )
    notes = [
        "La elección del diámetro de alambre por espesor es criterio de oficio.",
        "Amperaje y voltaje con confianza de práctica general: son los de la ficha "
        "Lincoln para ese alambre y transferencia, que se eligen por espesor.",
    ]
    if transfer == "spray":
        notes.append(
            "Práctica general (sin fuente en la investigación): la transferencia "
            "en spray solo se usa en posiciones plana y horizontal; en chapa "
            "gruesa, el cortocircuito conlleva riesgo de falta de fusión."
        )
    return WeldParameters(
        diameter_mm=Measure(
            unit=_MM,
            minimum=wire,
            maximum=wire,
            confidence=Confidence.PRACTICA_GENERAL,
            source_ids=(SRC_PRACTICE,),
        ),
        amperage_a=_capped(
            _A,
            row.amps[0],
            row.amps[1],
            row_confidence=Confidence.VERIFICADO,
            row_source_ids=source,
            selection_confidence=Confidence.PRACTICA_GENERAL,
            selection_source_ids=(SRC_PRACTICE,),
            cap_note=_PRACTICE_CAP_NOTE.format(why=why, source="Lincoln SuperArc L-56"),
        ),
        voltage_v=_capped(
            _V,
            row.volts[0],
            row.volts[1],
            row_confidence=Confidence.VERIFICADO,
            row_source_ids=source,
            selection_confidence=Confidence.PRACTICA_GENERAL,
            selection_source_ids=(SRC_PRACTICE,),
            cap_note=_PRACTICE_CAP_NOTE.format(why=why, source="Lincoln SuperArc L-56"),
        ),
        current=electrical.ER70S6_CURRENT,
        transfer=row.transfer,
        shielding_gas=row.gas,
        notes=tuple(notes),
    )


# --- GMAW, aluminium ----------------------------------------------------------------


def _nearest_thickness(thickness_mm: float) -> Tuple[float, Optional[Tuple[float, float]]]:
    """Closest tabulated thickness; equidistant -> the thinner (cooler) row.

    Returns the chosen thickness and, on a tie, the (lower, upper) pair.
    """
    tabulated = sorted({row.thickness_mm for row in electrical.HOBART_ROWS})
    distance = {t: round(abs(t - thickness_mm), 9) for t in tabulated}
    best = min(distance.values())
    closest = [t for t in tabulated if distance[t] == best]
    tie = (closest[0], closest[-1]) if len(closest) > 1 else None
    return closest[0], tie


def _aluminium(designation: str, thickness_mm: float) -> WeldParameters:
    low = min(r.thickness_mm for r in electrical.HOBART_ROWS)
    high = max(r.thickness_mm for r in electrical.HOBART_ROWS)
    if not low <= thickness_mm <= high:
        reason = (
            f"El espesor está fuera de la tabla de Hobart ({low:g} a {high:g} mm); "
            f"{NO_DATA_REASON}"
        )
        return WeldParameters(
            diameter_mm=Measure.unavailable(_MM, reason),
            amperage_a=Measure.unavailable(_A, reason),
            voltage_v=Measure.unavailable(_V, reason),
            current=electrical.HOBART_CURRENT,
            shielding_gas=electrical.HOBART_GAS,
        )

    tabulated, tie = _nearest_thickness(thickness_mm)
    rows = sorted(
        (r for r in electrical.HOBART_ROWS if r.thickness_mm == tabulated),
        key=lambda r: r.wire_mm,
    )
    use_4xxx = designation in _HOBART_4XXX
    column = "4xxx" if use_4xxx else "5xxx"

    def values(row: HobartRow) -> Tuple[float, float]:
        return row.col_4xxx if use_4xxx else row.col_5xxx

    row = rows[0]
    amps, volts = values(row)
    source = (electrical.HOBART_SOURCE_ID,)
    notes = [
        f"Valores típicos de Hobart (argón puro, DC+, columna {column}) para el "
        f"espesor tabulado de {tabulated:g} mm; espesor real {thickness_mm:g} mm. "
        "No se interpola."
    ]
    if tie is not None:
        notes.append(
            f"Espesor equidistante entre {tie[0]:g} y {tie[1]:g} mm (empate): se "
            "usa la fila más delgada (la de menor corriente y calor aportado)."
        )
    if len(rows) > 1:
        others = "; ".join(
            f"alambre de {r.wire_mm:g} mm, {values(r)[0]:g} A, {values(r)[1]:g} V"
            for r in rows[1:]
        )
        notes.append(f"También tabulado para ese espesor: {others}.")
    if designation == "ER5183":
        notes.append("Se aplica la columna 5xxx de la tabla, también para ER5183.")

    return WeldParameters(
        diameter_mm=Measure(
            unit=_MM,
            minimum=row.wire_mm,
            maximum=row.wire_mm,
            confidence=Confidence.VERIFICADO,
            source_ids=source,
        ),
        amperage_a=Measure(
            unit=_A,
            minimum=amps,
            maximum=amps,
            typical=True,
            confidence=Confidence.VERIFICADO,
            source_ids=source,
        ),
        voltage_v=Measure(
            unit=_V,
            minimum=volts,
            maximum=volts,
            typical=True,
            confidence=Confidence.VERIFICADO,
            source_ids=source,
        ),
        current=electrical.HOBART_CURRENT,
        shielding_gas=electrical.HOBART_GAS,
        tabulated_thickness_mm=tabulated,
        notes=tuple(notes),
    )


# --- No verified data ---------------------------------------------------------------


def _without_data(filler: Filler, thickness_mm: float) -> WeldParameters:
    reason = f"{filler.designation}: {NO_DATA_REASON}"
    if filler.process == "SMAW":
        diameter = _diameter_measure(_target_diameter(thickness_mm))
    else:
        diameter = Measure.unavailable(_MM, reason)
    return WeldParameters(
        diameter_mm=diameter,
        amperage_a=Measure.unavailable(_A, reason),
        voltage_v=Measure.unavailable(_V, reason),
        notes=("Consultar la ficha técnica del consumible antes de soldar.",),
    )


__all__ = ["parameters_for"]
