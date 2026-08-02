# ONNX Inference Specification

## Purpose

Serve both YOLO models (surface, weld) via ONNX Runtime for device-agnostic
inference, while retaining `.pt` weights as a fallback and guaranteeing
parity within a defined tolerance.

## Requirements

### Requirement: ONNX Export of Both YOLO Models

The system SHALL export both the surface-defect and weld-defect YOLO models
to ONNX format.

#### Scenario: Model export runs
- **WHEN** a trained `.pt` model is exported
- **THEN** the system SHALL produce a corresponding `.onnx` file usable by ONNX Runtime

### Requirement: ONNX Runtime Serving

The system SHALL serve inference for both models via ONNX Runtime as the
primary inference path in the API.

#### Scenario: API performs inference
- **WHEN** the surface or weld inference endpoint is called
- **THEN** the system SHALL run inference using the ONNX Runtime session for that model

### Requirement: .pt Fallback Retention

The system SHALL retain the original `.pt` weights alongside the ONNX
exports and SHALL be able to fall back to `.pt` inference if ONNX parity
fails.

#### Scenario: ONNX parity check fails for a model
- **GIVEN** the ONNX-vs-`.pt` parity test fails for a given model
- **WHEN** that model is deployed
- **THEN** the system SHALL be configurable to use the `.pt` weights for that model instead of ONNX

### Requirement: ONNX-vs-.pt Parity Requirement

The system SHALL verify that ONNX inference outputs match `.pt` inference
outputs within a defined tolerance for the same input.

#### Scenario: Parity test executes
- **GIVEN** a fixed set of test images
- **WHEN** the parity test runs both `.pt` and ONNX inference
- **THEN** detection classes and confidence scores SHALL match within the configured tolerance
- **AND** a failing comparison SHALL fail the parity test explicitly, not silently pass
