"""Golden-pattern CRUD with capture-time ArUco rejection.

Spec: `contaminant-detection` — "Golden Pattern Management" (both scenarios) and
"Statistical Golden Pattern Signature" (scenario "Signature computed from
reference capture").
Design: `Module A Pipeline` capture-time validation preamble, SQLite Schema
(`patterns.signature_json`).
"""

from __future__ import annotations

import json
import uuid

import pytest

from api.storage import patterns as patterns_store
from api.storage.ids import InvalidIdentifierError
from modules.contaminant import PatternCaptureError, PatternSignature
from tests.unit.fixtures import contaminant as fx

pytestmark = pytest.mark.integration


def _count(db):
    return db.connection().execute("SELECT count(*) FROM patterns").fetchone()[0]


def _create(db, *, material="A36", lote="L-001", seed=0, **kwargs):
    return patterns_store.create_pattern(
        db,
        reference_image=fx.golden_pattern_image(seed=seed),
        material=material,
        lote=lote,
        roi=fx.ROI,
        critical_zone=fx.CRITICAL_ZONE,
        **kwargs,
    )


# --- Scenario: Operator captures a new Golden Pattern ---------------------


def test_capture_persists_id_material_lote_and_capture_date(db):
    record = _create(db, material="A36", lote="L-001")

    row = db.connection().execute(
        "SELECT * FROM patterns WHERE id = ?", (record.id,)
    ).fetchone()
    assert row["material"] == "A36"
    assert row["lote"] == "L-001"
    assert row["capture_date"]
    assert row["id"] == record.id


def test_pattern_id_is_a_server_generated_uuid(db):
    record = _create(db)

    assert uuid.UUID(record.id).version == 4


def test_capture_persists_the_signature_computed_at_capture_time(db):
    record = _create(db)

    row = db.connection().execute(
        "SELECT signature_json FROM patterns WHERE id = ?", (record.id,)
    ).fetchone()
    payload = json.loads(row["signature_json"])
    assert set(payload) == {
        "pattern_mean_lab",
        "channel_means",
        "channel_stds",
        "sigma_delta_e",
    }
    assert PatternSignature.from_dict(payload) == record.signature
    assert record.signature.sigma_delta_e > 0.0


def test_capture_reuses_module_a_pattern_creation(db):
    """The signature must match `create_golden_pattern`'s, not a local recompute."""
    from modules.contaminant import create_golden_pattern

    image = fx.golden_pattern_image(seed=0)
    expected = create_golden_pattern(
        image, roi=fx.ROI, critical_zone=fx.CRITICAL_ZONE
    ).signature

    record = _create(db, seed=0)

    assert record.signature == expected


def test_recalibration_policy_is_recorded(db):
    record = _create(db, recal_policy="per-lote")

    assert record.recal_policy == "per-lote"
    row = db.connection().execute(
        "SELECT recal_policy FROM patterns WHERE id = ?", (record.id,)
    ).fetchone()
    assert row["recal_policy"] == "per-lote"


# --- Scenario: capture rejected — no ArUco marker in reference image ------


def test_reference_image_without_marker_is_rejected_and_never_stored(db):
    with pytest.raises(PatternCaptureError) as excinfo:
        patterns_store.create_pattern(
            db,
            reference_image=fx.golden_pattern_image(with_marker=False),
            material="A36",
            lote="L-002",
            roi=fx.ROI,
        )

    assert "no ArUco marker in reference image" in str(excinfo.value)
    assert _count(db) == 0


def test_rejection_does_not_leak_a_partial_row_between_valid_captures(db):
    _create(db, lote="L-001")
    with pytest.raises(PatternCaptureError):
        patterns_store.create_pattern(
            db,
            reference_image=fx.golden_pattern_image(with_marker=False),
            material="A36",
            lote="L-002",
            roi=fx.ROI,
        )
    _create(db, lote="L-003")

    assert _count(db) == 2
    assert patterns_store.list_patterns(db, lote="L-002") == []


# --- Scenario: Operator selects an existing Golden Pattern ----------------


def test_get_pattern_round_trips_the_full_record(db):
    created = _create(db, recal_policy="per-lote")

    fetched = patterns_store.get_pattern(db, created.id)

    assert fetched == created


def test_get_pattern_returns_none_for_an_unknown_id(db):
    from api.storage.ids import new_id

    assert patterns_store.get_pattern(db, new_id()) is None


def test_get_pattern_validates_the_identifier_before_querying(db):
    with pytest.raises(InvalidIdentifierError):
        patterns_store.get_pattern(db, "../../etc/passwd")


def test_list_patterns_filters_by_material_and_lote(db):
    a1 = _create(db, material="A36", lote="L-001")
    _create(db, material="A36", lote="L-002")
    _create(db, material="S355", lote="L-001")

    assert [p.id for p in patterns_store.list_patterns(db, material="A36", lote="L-001")] == [a1.id]
    assert len(patterns_store.list_patterns(db, material="A36")) == 2
    assert len(patterns_store.list_patterns(db, lote="L-001")) == 2
    assert len(patterns_store.list_patterns(db)) == 3


def test_list_patterns_is_ordered_by_capture_date_descending(db):
    older = _create(db, lote="L-001", capture_date="2026-01-01T00:00:00+00:00")
    newer = _create(db, lote="L-002", capture_date="2026-02-01T00:00:00+00:00")

    assert [p.id for p in patterns_store.list_patterns(db)] == [newer.id, older.id]


# --- Update / delete ------------------------------------------------------


def test_recalibration_can_be_recorded_after_capture(db):
    record = _create(db)

    updated = patterns_store.set_recalibration(
        db, record.id, recal_policy="monthly", recal_date="2026-03-01T00:00:00+00:00"
    )

    assert updated.recal_policy == "monthly"
    assert updated.recal_date == "2026-03-01T00:00:00+00:00"
    assert patterns_store.get_pattern(db, record.id) == updated


def test_set_recalibration_on_an_unknown_pattern_returns_none(db):
    from api.storage.ids import new_id

    assert patterns_store.set_recalibration(db, new_id(), recal_policy="monthly") is None


def test_delete_pattern_removes_the_row(db):
    record = _create(db)

    assert patterns_store.delete_pattern(db, record.id) is True
    assert patterns_store.get_pattern(db, record.id) is None
    assert patterns_store.delete_pattern(db, record.id) is False
