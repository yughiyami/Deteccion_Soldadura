# Welding Inspection System — Baseline Spec

Source-of-truth spec for the current (pre-`pre-weld-modules`) system state, established by `sdd-init`. Future changes append deltas under `openspec/changes/{change-name}/specs/welding-inspection/spec.md` and merge into this file on archive.

## Context

Sistema de Gestion de Calidad de Soldadura con IA — a Streamlit application that guides an operator through: Datos -> Inspeccion -> Validacion -> Reporte. It runs two YOLOv8 inference models and generates technical report "fichas" (Trazabilidad, Geometria, Defectologia, Dimensionalidad).

## Requirement: Surface Defect Inspection

The system MUST run the surface defect YOLOv8 model (`models/surface_model.pt`, GC10-DET based) against the material image before welding.

#### Scenario: Operator uploads a base-material image
- **WHEN** the operator uploads an image during the Inspeccion step
- **THEN** the system SHALL run surface-model inference and report any of: Punching, Weld_line, Crescent_gap, Water_spot, Oil_spot, Silk_spot, Inclusion, Rolled_pit, Crease, Waist_folding

## Requirement: Weld Defect Inspection

The system MUST run the welding defect YOLOv8 model (`models/welding_model.pt`, Roboflow-based) against the post-weld image.

#### Scenario: Operator uploads a post-weld image
- **WHEN** the operator uploads an image after welding
- **THEN** the system SHALL run weld-model inference and report any of: Bad Welding, Crack, Excess Reinforcement, Good Welding, Porosity, Spatters, Undercut
- **AND** "Bad Welding" SHALL be mapped to "Cordon Irregular" in the generated report

## Requirement: Technical Report Generation

The system MUST generate technical "fichas" (Trazabilidad, Geometria, Defectologia, Dimensionalidad) using field definitions in `fichas_config.py`.

#### Scenario: Validation step completes
- **WHEN** the operator completes the Validacion step
- **THEN** the system SHALL generate a report with data collected across the guided workflow

## Requirement: Deployment

The system MUST be deployable via Docker.

#### Scenario: Operator runs docker-compose up
- **WHEN** `docker-compose up --build` is run
- **THEN** the Streamlit app SHALL be reachable at `http://localhost:8501`
