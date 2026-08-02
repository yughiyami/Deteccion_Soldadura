"""Measurement-recovery state machine: attempt counter + manual unlock.

Spec: `measurement-recovery` — "Recapture Attempt Limit" (both scenarios),
"Manual Inspector Entry" (both scenarios), "Guided Recapture on NO MEDIBLE".
Design: `measurement-recovery (state machine)` — the increment MUST be a single
atomic SQL statement, never a read-then-write, and the FIRST failure has no row
yet, so it must be an UPSERT rather than a silently no-op UPDATE.
"""

from __future__ import annotations

import pytest

from api.storage import measurements as measurements_store
from api.storage import recovery
from api.storage.ids import InvalidIdentifierError, new_id
from modules.contaminant.result import no_medible as contaminant_no_medible
from modules.vgroove.result import no_medible as vgroove_no_medible

pytestmark = pytest.mark.integration


def _no_medible_measurement(db, cause="image blurry", joint_id=None):
    return measurements_store.record_measurement(
        db,
        joint_id=joint_id or new_id(),
        result=vgroove_no_medible(cause),
    )


# --- Atomic counter -------------------------------------------------------


def test_the_first_failure_creates_the_row_via_upsert(db):
    """A naive UPDATE would be a silent no-op: there is no row yet."""
    measurement = _no_medible_measurement(db)

    state = recovery.record_failed_attempt(db, measurement.id, "image blurry")

    assert state.attempts == 1
    assert state.last_cause == "image blurry"
    assert state.unlocked_manual is False


def test_repeated_failures_increment_the_counter(db):
    measurement = _no_medible_measurement(db)

    counts = [
        recovery.record_failed_attempt(db, measurement.id, "image blurry").attempts
        for _ in range(3)
    ]

    assert counts == [1, 2, 3]


def test_the_increment_uses_a_single_atomic_sql_statement():
    """Guard the ADR: `attempts = attempts + 1` in SQL, no read-then-write."""
    sql = " ".join(recovery.INCREMENT_ATTEMPT_SQL.split()).lower()

    assert sql.startswith("insert into recapture_attempts")
    assert "on conflict(measurement_id) do update set" in sql
    assert "attempts = recapture_attempts.attempts + 1" in sql
    assert "last_cause = excluded.last_cause" in sql
    assert sql.count(";") == 0


def test_no_sql_statement_interpolates_values(db):
    """Parameterized queries only — never string interpolation."""
    for statement in recovery.ALL_STATEMENTS:
        assert "%" not in statement
        assert ".format(" not in statement
        assert "?" in statement


def test_the_last_cause_is_overwritten_by_the_newest_diagnosis(db):
    measurement = _no_medible_measurement(db)

    recovery.record_failed_attempt(db, measurement.id, "image blurry")
    state = recovery.record_failed_attempt(db, measurement.id, "insufficient resolution")

    assert state.last_cause == "insufficient resolution"


def test_causes_from_both_modules_drive_the_same_state_machine(db):
    """Module A and Module B NO MEDIBLE causes share one counter table."""
    measurement = _no_medible_measurement(db)

    recovery.record_failed_attempt(
        db, measurement.id, vgroove_no_medible("image blurry").cause
    )
    state = recovery.record_failed_attempt(
        db, measurement.id, contaminant_no_medible("pattern not selected").cause
    )

    assert state.attempts == 2
    assert state.last_cause == "pattern not selected"


def test_an_arbitrary_new_cause_string_is_stored_verbatim(db):
    """The cause taxonomy is explicitly NON-EXHAUSTIVE; storage must not gate it."""
    measurement = _no_medible_measurement(db)

    state = recovery.record_failed_attempt(db, measurement.id, "lens fogged over")

    assert state.last_cause == "lens fogged over"


def test_counters_of_different_measurements_are_independent(db):
    first = _no_medible_measurement(db)
    second = _no_medible_measurement(db)

    recovery.record_failed_attempt(db, first.id, "image blurry")
    recovery.record_failed_attempt(db, first.id, "image blurry")
    recovery.record_failed_attempt(db, second.id, "image blurry")

    assert recovery.get_state(db, first.id).attempts == 2
    assert recovery.get_state(db, second.id).attempts == 1


def test_identifiers_are_validated_before_any_db_use(db):
    with pytest.raises(InvalidIdentifierError):
        recovery.record_failed_attempt(db, "../../etc/passwd", "image blurry")
    with pytest.raises(InvalidIdentifierError):
        recovery.get_state(db, "../../etc/passwd")


# --- Attempt limit --------------------------------------------------------


def test_unknown_measurement_starts_at_zero_attempts(db):
    state = recovery.get_state(db, new_id())

    assert state.attempts == 0
    assert state.last_cause is None
    assert state.unlocked_manual is False


def test_manual_entry_stays_locked_below_the_limit(db):
    measurement = _no_medible_measurement(db)

    for _ in range(recovery.MAX_RECAPTURE_ATTEMPTS - 1):
        state = recovery.record_failed_attempt(db, measurement.id, "image blurry")
        assert state.unlocked_manual is False


def test_the_third_failure_unlocks_manual_entry(db):
    measurement = _no_medible_measurement(db)

    for _ in range(recovery.MAX_RECAPTURE_ATTEMPTS):
        state = recovery.record_failed_attempt(db, measurement.id, "image blurry")

    assert recovery.MAX_RECAPTURE_ATTEMPTS == 3
    assert state.attempts == 3
    assert state.unlocked_manual is True
    row = db.connection().execute(
        "SELECT unlocked_manual FROM recapture_attempts WHERE measurement_id = ?",
        (measurement.id,),
    ).fetchone()
    assert row["unlocked_manual"] == 1


def test_the_unlock_is_never_revoked_by_further_failures(db):
    measurement = _no_medible_measurement(db)

    for _ in range(recovery.MAX_RECAPTURE_ATTEMPTS + 2):
        state = recovery.record_failed_attempt(db, measurement.id, "image blurry")

    assert state.attempts == 5
    assert state.unlocked_manual is True


# --- Manual inspector entry ----------------------------------------------


def test_manual_entry_before_three_failures_is_rejected(db):
    measurement = _no_medible_measurement(db)
    recovery.record_failed_attempt(db, measurement.id, "image blurry")

    with pytest.raises(recovery.ManualEntryLockedError) as excinfo:
        recovery.submit_manual_entry(
            db, measurement.id, value={"angle_deg": 60.0, "root_gap_mm": 2.5}
        )

    assert excinfo.value.http_status == 409
    assert excinfo.value.attempts == 1
    assert excinfo.value.required_attempts == recovery.MAX_RECAPTURE_ATTEMPTS
    assert len(measurements_store.list_measurements(db, measurement.joint_id)) == 1


def test_manual_entry_with_no_recorded_failures_is_rejected(db):
    measurement = _no_medible_measurement(db)

    with pytest.raises(recovery.ManualEntryLockedError):
        recovery.submit_manual_entry(
            db, measurement.id, value={"angle_deg": 60.0, "root_gap_mm": 2.5}
        )


def _exhaust(db, measurement_id, cause="image blurry"):
    for _ in range(recovery.MAX_RECAPTURE_ATTEMPTS):
        recovery.record_failed_attempt(db, measurement_id, cause)


def test_manual_entry_after_three_failures_records_manual_provenance(db):
    measurement = _no_medible_measurement(db)
    _exhaust(db, measurement.id)

    record = recovery.submit_manual_entry(
        db, measurement.id, value={"angle_deg": 60.0, "root_gap_mm": 2.5}
    )

    assert record.provenance == measurements_store.PROVENANCE_MANUAL
    assert record.joint_id == measurement.joint_id
    assert record.kind == measurement.kind
    assert record.id != measurement.id


def test_manual_entry_preserves_the_no_medible_audit_trail(db):
    measurement = _no_medible_measurement(db)
    _exhaust(db, measurement.id)

    recovery.submit_manual_entry(
        db, measurement.id, value={"angle_deg": 60.0, "root_gap_mm": 2.5}
    )

    rows = measurements_store.list_measurements(db, measurement.joint_id)
    assert {r.verdict for r in rows} == {"NO MEDIBLE", "APROBADO"}
    assert {r.provenance for r in rows} == {"auto", "manual"}


def test_manual_entry_applies_the_same_aws_d11_acceptance_rules(db):
    measurement = _no_medible_measurement(db)
    _exhaust(db, measurement.id)

    record = recovery.submit_manual_entry(
        db, measurement.id, value={"angle_deg": 70.0, "root_gap_mm": 2.5}
    )

    assert record.verdict == "RECHAZADO"
    assert record.fired_rules == [
        "included angle out of AWS D1.1 range (55-65°)"
    ]


def test_manual_contaminant_entry_applies_the_contaminant_rules(db):
    measurement = measurements_store.record_measurement(
        db, joint_id=new_id(), result=contaminant_no_medible("pattern not selected")
    )
    _exhaust(db, measurement.id, "pattern not selected")

    record = recovery.submit_manual_entry(
        db, measurement.id, value={"global_area_pct": 3.0, "critical_area_pct": 0.1}
    )

    assert record.kind == measurements_store.KIND_CONTAMINANT
    assert record.verdict == "RECHAZADO"
    assert record.fired_rules == ["global area rule (AWS D1.1, threshold=2.0%)"]


def test_manual_entry_for_an_unknown_measurement_is_refused(db):
    with pytest.raises(recovery.MeasurementNotFoundError):
        recovery.submit_manual_entry(
            db, new_id(), value={"angle_deg": 60.0, "root_gap_mm": 2.5}
        )


def test_manual_entry_requires_the_values_its_kind_needs(db):
    measurement = _no_medible_measurement(db)
    _exhaust(db, measurement.id)

    with pytest.raises(ValueError):
        recovery.submit_manual_entry(db, measurement.id, value={"angle_deg": 60.0})
