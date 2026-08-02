# Inspection API Specification

## Purpose

FastAPI REST surface exposing surface/weld YOLO inference, contaminant
detection (Module A), V-groove metrology (Module B), ficha generation, and
Golden Pattern management, consumed by the Streamlit UI as a thin client.
No authentication in this change (local/docker network only).

## Requirements

### Requirement: No Authentication

The API SHALL NOT implement authentication or authorization in this change.
It is intended for local/docker-network deployment only.

#### Scenario: Any client calls an endpoint
- **WHEN** a request reaches any endpoint without credentials
- **THEN** the system SHALL process the request normally, without an auth check

### Requirement: Surface YOLO Endpoint

The API SHALL expose an endpoint that runs surface-defect YOLO inference
(ONNX-served) on an uploaded base-material image.

#### Scenario: Valid image submitted
- **WHEN** a client POSTs a base-material image to the surface-inference endpoint
- **THEN** the system SHALL return detected surface defect classes and bounding boxes

### Requirement: Weld YOLO Endpoint

The API SHALL expose an endpoint that runs weld-defect YOLO inference
(ONNX-served) on an uploaded post-weld image.

#### Scenario: Valid image submitted
- **WHEN** a client POSTs a post-weld image to the weld-inference endpoint
- **THEN** the system SHALL return detected weld defect classes and bounding boxes

### Requirement: Module A (Contaminant Detection) Endpoint

The API SHALL expose an endpoint that runs contaminant detection against a
selected Golden Pattern and returns the verdict (APROBADO/RECHAZADO/NO MEDIBLE)
with fired-rule attribution and, when NO MEDIBLE, the diagnosed cause.

#### Scenario: Valid capture and pattern id submitted
- **WHEN** a client POSTs an image and Golden Pattern id
- **THEN** the system SHALL return verdict (APROBADO/RECHAZADO/NO MEDIBLE), fired rule(s), measured area percentages, and cause if NO MEDIBLE

### Requirement: Module B (V-Groove Metrology) Endpoint

The API SHALL expose an endpoint that runs V-groove metrology and returns
angle, root gap, calibration K, and verdict (APROBADO/RECHAZADO/NO MEDIBLE).

#### Scenario: Valid capture submitted
- **WHEN** a client POSTs a pre-weld joint image
- **THEN** the system SHALL return angle, root gap, calibration K, and verdict with cause if NO MEDIBLE

### Requirement: Ficha Generation Endpoint

The API SHALL expose an endpoint that generates and returns a downloadable
PDF ficha for an inspected joint.

#### Scenario: Joint has complete inspection data
- **WHEN** a client requests ficha generation for a joint id
- **THEN** the system SHALL return a PDF containing annotated images, measured values, thresholds, verdicts with rule attribution, NO MEDIBLE cause / diagnosis (when applicable, for audit trail), AWS D1.1 references, and provenance

### Requirement: Golden Pattern Management Endpoints

The API SHALL expose endpoints to create (capture), list, and select Golden
Patterns per material/lote, backed by the SQLite `patterns` table.

#### Scenario: Client creates a new pattern
- **WHEN** a client POSTs a reference capture with material and lote
- **THEN** the system SHALL persist and return the new pattern id and capture date

#### Scenario: Pattern capture rejected — no ArUco marker in reference image
- **WHEN** a client POSTs a reference capture in which no ArUco marker is detected
- **THEN** the system SHALL reject the request with HTTP 422 and the error "no ArUco marker in reference image — pattern not stored"
- **AND** SHALL NOT persist the pattern (this is a pattern-creation error, distinct from and not a NO MEDIBLE outcome)

#### Scenario: Client lists patterns for a material/lote
- **WHEN** a client GETs patterns filtered by material/lote
- **THEN** the system SHALL return matching pattern records with id and capture date
