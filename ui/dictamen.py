"""Final-verdict gate (pure: no Streamlit, no I/O).

The inspector's dictamen never has a default. Confirming APROBADO while the
record says otherwise (a module verdict RECHAZADO, or a measurement NO MEDIBLE
with no manual value) is allowed, but only with a written justification: the
decision stays human, the contradiction becomes explicit and auditable.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Tuple

APPROVED = "APROBADO"
REJECTED = "RECHAZADO"
OPTIONS = (APPROVED, REJECTED)

#: A justification shorter than this (after stripping) is a token, not a reason.
MIN_JUSTIFICATION_CHARS = 10

NO_MEDIBLE = "NO MEDIBLE"
_MANUAL = "manual"

#: Module label by measurement kind, in the order the evaluation step shows them.
MODULE_LABELS = {
    "contaminant": "Módulo A — Contaminación superficial",
    "vgroove": "Módulo B — Metrología de la junta en V",
}


#: `auto_data` keys holding the YOLO responses the PDF prints next to the dictamen.
INFERENCE_KEYS = ("weld_inference", "surface_inference")


@dataclass(frozen=True)
class Decision:
    can_confirm: bool
    #: Why an APROBADO contradicts the record; empty when it does not.
    conflicts: Tuple[str, ...] = ()
    #: True when the record contradicts APROBADO (a written reason is required).
    needs_justification: bool = False
    #: Why confirmation is blocked; ``None`` when it is not.
    message: Optional[str] = None


def conflicts(measurements: Optional[Mapping[str, Any]]) -> Tuple[str, ...]:
    """What in the record contradicts approving the joint, in display order."""
    if not isinstance(measurements, Mapping):
        return ()
    found = []
    for kind, label in MODULE_LABELS.items():
        response = measurements.get(kind)
        if not isinstance(response, Mapping):
            continue
        verdict = response.get("verdict")
        if verdict == REJECTED:
            found.append(f"{label}: el módulo dictaminó {REJECTED}.")
        elif verdict == NO_MEDIBLE and response.get("provenance") != _MANUAL:
            found.append(f"{label}: {NO_MEDIBLE} y sin valor manual registrado.")
    return tuple(found)


def evidence_fingerprint(ficha: Mapping[str, Any]) -> str:
    """A digest of the evidence the inspector is judging: what the dictamen is valid for.

    It covers the module measurements (id and verdict) and the YOLO responses the
    PDF prints, so the same fingerprint tells whether a confirmed dictamen or a
    built PDF still describes the session. Image bytes are not part of it.
    """
    measurements = ficha.get("measurements") or {}
    auto = ficha.get("auto_data") or {}
    evidence = {
        "measurements": {
            kind: [response.get("measurement_id"), response.get("verdict")]
            for kind, response in measurements.items()
            if isinstance(response, Mapping)
        },
        "inferences": {key: auto[key] for key in INFERENCE_KEYS if auto.get(key)},
    }
    return hashlib.sha256(json.dumps(evidence, sort_keys=True, default=str).encode()).hexdigest()


def is_confirmed(ficha: Mapping[str, Any]) -> bool:
    """True while the confirmed dictamen still matches the current evidence."""
    return bool(ficha.get("dictamen")) and ficha.get("dictamen_evidence") == evidence_fingerprint(ficha)


def needs_reconfirmation(ficha: Mapping[str, Any]) -> bool:
    """A dictamen was confirmed, but the evidence changed afterwards."""
    return bool(ficha.get("dictamen")) and not is_confirmed(ficha)


def decide(
    verdict: Any, observations: Optional[str], measurements: Optional[Mapping[str, Any]]
) -> Decision:
    """Whether ``verdict`` may be confirmed with these observations."""
    if verdict not in OPTIONS:
        return Decision(
            False, message="Seleccione el dictamen final: no hay un valor por defecto."
        )
    if verdict == REJECTED:
        return Decision(True)
    found = conflicts(measurements)
    if not found:
        return Decision(True)
    justified = len((observations or "").strip()) >= MIN_JUSTIFICATION_CHARS
    return Decision(
        can_confirm=justified,
        conflicts=found,
        needs_justification=True,
        message=None
        if justified
        else (
            "Para aprobar contra la evidencia registrada, escriba en las observaciones "
            f"la justificación (al menos {MIN_JUSTIFICATION_CHARS} caracteres)."
        ),
    )


__all__ = [
    "APPROVED",
    "MIN_JUSTIFICATION_CHARS",
    "MODULE_LABELS",
    "OPTIONS",
    "REJECTED",
    "Decision",
    "INFERENCE_KEYS",
    "conflicts",
    "decide",
    "evidence_fingerprint",
    "is_confirmed",
    "needs_reconfirmation",
]
