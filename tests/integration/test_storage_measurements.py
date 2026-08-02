"""Measurement persistence + provenance tagging + the two-dataclass adapter.

Spec: `measurement-recovery` — "Provenance Tracking".
Design: SQLite Schema (`measurements`), `Interfaces / Contracts`.

`ContaminantResult` and `VGrooveResult` are NOT the same shape, so a small
adapter projects both onto the uniform `measurements` row (verdict / cause /
fired_rules) while keeping their module-specific values in `value_json`.
"""

from __future__ import annotations

import json
import uuid

import pytest

from api.storage import measurements as store
from api.storage.ids import InvalidIdentifierError, new_id
from modules.contaminant.result import ContaminantResult
from modules.contaminant.result import Verdict as ContaminantVerdict
from modules.contaminant.result import no_medible as contaminant_no_medible
from modules.vgroove.result import VGrooveResult
from modules.vgroove.result import Verdict as VGrooveVerdict
from modules.vgroove.result import no_medible as vgroove_no_medible

pytestmark = pytest.mark.integration

CONTAMINANT_RECHAZADO = ContaminantResult(
    verdict=ContaminantVerdict.RECHAZADO,
    cause=None,
    fired_rules=["global area rule, AWS D1.1, threshold=2.0%"],
    global_area_pct=3.1,
    critical_area_pct=0.9,
)
VGROOVE_APROBADO = VGrooveResult(
    verdict=VGrooveVerdict.APROBADO,
    cause=None,
    fired_rules=[],
    angle_deg=60.0,
    root_gap_mm=2.4,
    K_px_mm=8.0,
)


def _row(db, measurement_id):
    return db.connection().execute(
        "SELECT * FROM measurements WHERE id = ?", (measurement_id,)
    ).fetchone()


# --- Adapter --------------------------------------------------------------


def test_adapter_projects_a_contaminant_result(db):
    adapted = store.adapt_result(CONTAMINANT_RECHAZADO)

    assert adapted.kind == store.KIND_CONTAMINANT
    assert adapted.verdict == "RECHAZADO"
    assert adapted.cause is None
    assert adapted.fired_rules == ["global area rule, AWS D1.1, threshold=2.0%"]
    assert adapted.value == {"global_area_pct": 3.1, "critical_area_pct": 0.9}


def test_adapter_projects_a_vgroove_result(db):
    adapted = store.adapt_result(VGROOVE_APROBADO)

    assert adapted.kind == store.KIND_VGROOVE
    assert adapted.verdict == "APROBADO"
    assert adapted.cause is None
    assert adapted.fired_rules == []
    assert adapted.value == {"angle_deg": 60.0, "root_gap_mm": 2.4, "K_px_mm": 8.0}


def test_adapter_carries_the_no_medible_cause_of_either_module(db):
    assert (
        store.adapt_result(contaminant_no_medible("pattern not selected")).cause
        == "pattern not selected"
    )
    assert (
        store.adapt_result(vgroove_no_medible("image blurry")).cause == "image blurry"
    )


def test_adapter_rejects_an_unknown_result_type(db):
    with pytest.raises(store.UnsupportedResultError):
        store.adapt_result(object())


# --- Writes ---------------------------------------------------------------


def test_recording_a_module_result_defaults_to_auto_provenance(db):
    joint_id = new_id()

    record = store.record_measurement(db, joint_id=joint_id, result=CONTAMINANT_RECHAZADO)

    row = _row(db, record.id)
    assert row["provenance"] == store.PROVENANCE_AUTO
    assert row["kind"] == store.KIND_CONTAMINANT
    assert row["joint_id"] == joint_id
    assert row["verdict"] == "RECHAZADO"
    assert json.loads(row["fired_rules"]) == CONTAMINANT_RECHAZADO.fired_rules
    assert row["cause"] is None
    assert row["created_at"]


def test_measurement_id_is_a_server_generated_uuid(db):
    record = store.record_measurement(
        db, joint_id=new_id(), result=VGROOVE_APROBADO
    )

    assert uuid.UUID(record.id).version == 4


def test_a_supplied_measurement_id_must_still_be_a_validated_uuid(db):
    with pytest.raises(InvalidIdentifierError):
        store.record_measurement(
            db,
            joint_id=new_id(),
            result=VGROOVE_APROBADO,
            measurement_id="../../etc/passwd",
        )


def test_joint_id_is_validated_before_any_db_use(db):
    with pytest.raises(InvalidIdentifierError):
        store.record_measurement(
            db, joint_id="../../etc/passwd", result=VGROOVE_APROBADO
        )


def test_no_medible_cause_is_persisted_and_fired_rules_stay_empty(db):
    result = vgroove_no_medible("bevel vertex not visible", k_px_mm=7.5)

    record = store.record_measurement(db, joint_id=new_id(), result=result)

    row = _row(db, record.id)
    assert row["verdict"] == "NO MEDIBLE"
    assert row["cause"] == "bevel vertex not visible"
    assert json.loads(row["fired_rules"]) == []
    assert json.loads(row["value_json"])["K_px_mm"] == 7.5


def test_both_module_result_types_write_the_same_row_shape(db):
    joint_id = new_id()

    store.record_measurement(db, joint_id=joint_id, result=CONTAMINANT_RECHAZADO)
    store.record_measurement(db, joint_id=joint_id, result=VGROOVE_APROBADO)

    rows = store.list_measurements(db, joint_id)
    assert {r.kind for r in rows} == {store.KIND_CONTAMINANT, store.KIND_VGROOVE}
    assert all(r.provenance == store.PROVENANCE_AUTO for r in rows)
    assert all(isinstance(r.fired_rules, list) for r in rows)


def test_manual_provenance_is_recorded_explicitly(db):
    record = store.record_manual_measurement(
        db,
        joint_id=new_id(),
        kind=store.KIND_VGROOVE,
        verdict="APROBADO",
        fired_rules=[],
        value={"angle_deg": 60.0, "root_gap_mm": 2.5},
    )

    assert _row(db, record.id)["provenance"] == store.PROVENANCE_MANUAL


def test_an_unknown_provenance_is_refused(db):
    with pytest.raises(ValueError):
        store.record_measurement(
            db, joint_id=new_id(), result=VGROOVE_APROBADO, provenance="guessed"
        )


def test_an_unknown_kind_is_refused(db):
    with pytest.raises(ValueError):
        store.record_manual_measurement(
            db,
            joint_id=new_id(),
            kind="telepathy",
            verdict="APROBADO",
            fired_rules=[],
            value={},
        )


def test_an_unknown_verdict_is_refused(db):
    with pytest.raises(ValueError):
        store.record_manual_measurement(
            db,
            joint_id=new_id(),
            kind=store.KIND_VGROOVE,
            verdict="MAYBE",
            fired_rules=[],
            value={},
        )


# --- Reads ----------------------------------------------------------------


def test_get_measurement_round_trips_the_record(db):
    created = store.record_measurement(
        db, joint_id=new_id(), result=CONTAMINANT_RECHAZADO
    )

    assert store.get_measurement(db, created.id) == created


def test_get_measurement_returns_none_when_absent(db):
    assert store.get_measurement(db, new_id()) is None


def test_list_measurements_is_scoped_to_one_joint(db):
    mine = new_id()
    theirs = new_id()
    store.record_measurement(db, joint_id=mine, result=VGROOVE_APROBADO)
    store.record_measurement(db, joint_id=theirs, result=VGROOVE_APROBADO)

    assert [r.joint_id for r in store.list_measurements(db, mine)] == [mine]
