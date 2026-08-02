-- Schema v1 — pre-weld inspection persistence.
--
-- Design reference: design.md "SQLite Schema" and the ADR "SQLite concurrency".
-- Every statement is idempotent (`IF NOT EXISTS`) so a re-run of migration 1 on
-- a partially created database is safe; version bookkeeping lives in
-- `schema_version` and is managed by `api/storage/migrations.py`.

-- Ordered migration bookkeeping. One row per applied step.
CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER NOT NULL PRIMARY KEY,
    name        TEXT    NOT NULL,
    applied_at  TEXT    NOT NULL
);

-- Golden patterns, one per material/lote capture.
-- `signature_json` holds the CAPTURE-TIME signature computed once by
-- `modules.contaminant.create_golden_pattern`: `pattern_mean_lab`, the
-- per-channel CIELAB mean/sigma (diagnostics), and the scalar `sigma_delta_e`.
-- It is reused UNMODIFIED by every later inspection and never recomputed from a
-- production capture.
CREATE TABLE IF NOT EXISTS patterns (
    id              TEXT NOT NULL PRIMARY KEY,
    material        TEXT NOT NULL,
    lote            TEXT NOT NULL,
    capture_date    TEXT NOT NULL,
    signature_json  TEXT NOT NULL,
    recal_policy    TEXT,
    recal_date      TEXT
);

CREATE INDEX IF NOT EXISTS idx_patterns_material_lote
    ON patterns (material, lote);

-- Generated technical reports. `pdf_path` is filled in by Slice 4b.
CREATE TABLE IF NOT EXISTS fichas (
    joint_id      TEXT NOT NULL PRIMARY KEY,
    created_at    TEXT NOT NULL,
    pdf_path      TEXT,
    payload_json  TEXT NOT NULL
);

-- One row per recorded measurement, from either CV module or a manual entry.
-- `cause` is NULLABLE and holds the NO MEDIBLE diagnosis (the `cause` field of
-- ContaminantResult / VGrooveResult) when the verdict is NO MEDIBLE; NULL
-- otherwise. `fired_rules` is a JSON array of rule-attribution strings.
CREATE TABLE IF NOT EXISTS measurements (
    id           TEXT NOT NULL PRIMARY KEY,
    joint_id     TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('contaminant', 'vgroove')),
    provenance   TEXT NOT NULL CHECK (provenance IN ('auto', 'manual')),
    value_json   TEXT NOT NULL,
    verdict      TEXT NOT NULL
                 CHECK (verdict IN ('APROBADO', 'RECHAZADO', 'NO MEDIBLE')),
    fired_rules  TEXT NOT NULL,
    cause        TEXT,
    created_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_measurements_joint_id
    ON measurements (joint_id, created_at);

-- Measurement-recovery state machine. One row per measurement that has failed
-- at least once; the row is created lazily by the UPSERT in
-- `api/storage/recovery.py` (the FIRST failure has no row, so a bare UPDATE
-- would be a silent no-op).
CREATE TABLE IF NOT EXISTS recapture_attempts (
    measurement_id   TEXT    NOT NULL PRIMARY KEY,
    attempts         INTEGER NOT NULL DEFAULT 0,
    last_cause       TEXT,
    unlocked_manual  INTEGER NOT NULL DEFAULT 0 CHECK (unlocked_manual IN (0, 1)),
    updated_at       TEXT    NOT NULL
);
