# Delta for Welding Inspection

## MODIFIED Requirements

### Requirement: Surface Defect Inspection

The system MUST run the surface defect YOLOv8 model (retrained, GC10-DET
based, served via ONNX Runtime with `models/surface_model.pt` retained as
fallback) against the material image before welding, via the FastAPI
inference endpoint.
(Previously: ran directly in-process against `models/surface_model.pt` from the Streamlit app, no API layer, no retraining.)

#### Scenario: Operator uploads a base-material image
- **WHEN** the operator uploads an image during the Inspeccion step
- **THEN** the Streamlit client SHALL call the surface-inference API endpoint
- **AND** the system SHALL report any of: Punching, Weld_line, Crescent_gap, Water_spot, Oil_spot, Silk_spot, Inclusion, Rolled_pit, Crease, Waist_folding

### Requirement: Weld Defect Inspection

The system MUST run the weld defect YOLOv8 model (retrained, Roboflow-based,
served via ONNX Runtime with `models/welding_model.pt` retained as fallback)
against the post-weld image, via the FastAPI inference endpoint.
(Previously: ran directly in-process against `models/welding_model.pt` from the Streamlit app, no API layer, no retraining.)

#### Scenario: Operator uploads a post-weld image
- **WHEN** the operator uploads an image after welding
- **THEN** the Streamlit client SHALL call the weld-inference API endpoint
- **AND** the system SHALL report any of: Bad Welding, Crack, Excess Reinforcement, Good Welding, Porosity, Spatters, Undercut
- **AND** "Bad Welding" SHALL be mapped to "Cordon Irregular" in the generated report

### Requirement: Technical Report Generation

The system MUST generate technical "fichas" (Trazabilidad, Geometria,
Defectologia, Dimensionalidad) as downloadable formal PDF documents (via
WeasyPrint or ReportLab), including annotated images, measured values,
thresholds, verdicts with rule attribution, NO MEDIBLE cause / diagnosis
(when applicable, for audit trail), AWS D1.1 references, and data
provenance (auto vs manual), using field definitions in `fichas_config.py`
and a stored history of fichas in SQLite.
(Previously: generated an in-app report from `fichas_config.py` field definitions with no PDF export, no rule attribution, no provenance, no persisted history.)

#### Scenario: Validation step completes
- **WHEN** the operator completes the Validacion step
- **THEN** the system SHALL generate a downloadable PDF ficha with data collected across the guided workflow, including Module A and Module B results
- **AND** the ficha SHALL be persisted to the SQLite fichas history

#### Scenario: Ficha includes provenance and rule attribution
- **WHEN** a ficha is generated for a joint with both automated and manual measurements
- **THEN** each measurement SHALL show provenance (auto/manual)
- **AND** each verdict SHALL show which AWS D1.1 rule fired

### Requirement: Deployment

The system MUST be deployable via Docker as two services: `api` (FastAPI +
ONNX inference) and `ui` (Streamlit as API client).
(Previously: single Streamlit service directly containing model inference.)

#### Scenario: Operator runs docker-compose up
- **WHEN** `docker-compose up --build` is run
- **THEN** the `api` service SHALL be reachable and serve inference/ficha endpoints
- **AND** the `ui` service (Streamlit) SHALL be reachable at `http://localhost:8501` and SHALL call the `api` service for all inference and ficha operations

## ADDED Requirements

### Requirement: Mandatory Model Retraining

The system SHALL retrain both the surface-defect and weld-defect YOLO models
using NEU-DET, GC10-DET, and Kaggle Welding Defect datasets. Training SHALL
run outside CI (local/Colab/Kaggle); only resulting weights and documented
before/after metrics SHALL be committed to the repository.

#### Scenario: Retraining completed
- **WHEN** a retraining run for a model completes outside CI
- **THEN** the repository SHALL receive the updated `.pt` weights, the corresponding ONNX export, and a documented before/after metrics comparison

#### Scenario: CI does not run training
- **WHEN** the CI pipeline executes
- **THEN** it SHALL NOT perform model training, only tests against committed artifacts

### Requirement: Automated Test Suite

The system SHALL introduce a pytest suite covering: unit tests for Module A
and Module B using synthetic fixtures with known contamination percentages,
known angles/gaps, and NO MEDIBLE paths; API integration tests; and an ONNX
vs `.pt` parity test.

#### Scenario: Test suite executes
- **WHEN** `pytest` is run
- **THEN** unit tests SHALL validate Module A/B outputs against known synthetic fixture values
- **AND** integration tests SHALL validate API endpoint contracts
- **AND** the parity test SHALL validate ONNX-vs-`.pt` agreement within tolerance
