# Contaminant Detection Specification

## Purpose

Classical-CV (no-ML) surface contamination inspection prior to welding, using
a per-material/lote golden-pattern chromatic signature compared in CIELAB
space against the captured image, enforcing AWS D1.1 area thresholds.

## Requirements

### Requirement: Golden Pattern Management

The system SHALL manage Golden Patterns per material and lote (batch), captured
or selected from the UI, persisted in SQLite (`patterns` table: id, material,
lote, capture date). The system SHALL record a recalibration policy per pattern.

#### Scenario: Operator captures a new Golden Pattern
- **GIVEN** a material and lote with no existing valid Golden Pattern
- **WHEN** the operator captures a reference image from the UI
- **AND** an ArUco marker is detected in the reference image
- **THEN** the system SHALL persist the pattern with id, material, lote, and capture date in SQLite

#### Scenario: Golden Pattern capture rejected — no ArUco marker in reference image
- **GIVEN** the operator captures a reference image from the UI
- **WHEN** no ArUco marker is detected in the reference image
- **THEN** the system SHALL reject the capture with an explicit error ("no ArUco marker in reference image — pattern not stored")
- **AND** SHALL NOT persist the pattern (this is a pattern-creation error, distinct from and not a NO MEDIBLE outcome)

#### Scenario: Operator selects an existing Golden Pattern
- **GIVEN** one or more Golden Patterns exist for a material/lote
- **WHEN** the operator selects a pattern for inspection
- **THEN** the system SHALL use that pattern's id and capture date as the reference for the ΔE comparison
- **AND** the ficha SHALL record the selected pattern id and capture date

### Requirement: Statistical Golden Pattern Signature

The system SHALL compute and persist the Golden Pattern signature at capture/
recalibration time, not a single reference pixel value. The persisted signature
SHALL include the mean CIELAB color (`pattern_mean_lab`), per-channel mean and
standard deviation in CIELAB (L, a, b — retained for diagnostics/future use),
AND the scalar `σ_ΔE`: the standard deviation of the ΔE2000 distances of the
golden pattern's own reference-region pixels from `pattern_mean_lab`. `σ_ΔE`
SHALL be computed ONCE at capture/recalibration time and persisted, and SHALL be
reused unmodified for every subsequent inspection — it SHALL NOT be recomputed
from a production capture.

#### Scenario: Signature computed from reference capture
- **WHEN** a Golden Pattern is captured or recalibrated
- **THEN** the system SHALL compute `pattern_mean_lab` and per-channel mean and standard deviation in CIELAB (L, a, b) across the reference region
- **AND** SHALL compute the scalar `σ_ΔE` as the standard deviation of the ΔE2000 distances of the reference-region pixels from `pattern_mean_lab`
- **AND** persist `pattern_mean_lab`, the per-channel statistics, and `σ_ΔE` alongside the pattern record for reuse unmodified in later inspections

### Requirement: Spatial Alignment via ArUco Homography

Before any ΔE2000 comparison (which is highly sensitive to spatial misregistration),
the system SHALL spatially register the production capture to the selected Golden
Pattern's reference frame using an ArUco marker as a shared spatial anchor. The system
SHALL detect the ArUco marker in both the stored pattern reference image and the new
capture, compute the homography mapping capture→pattern from the four marker corners,
and warp the capture into the pattern's reference frame. Alignment SHALL be considered
valid only when the marker is detected in the capture AND the homography re-projection
error of the marker corners is at or below a configurable tolerance (default ≤ 2.0 px).
Each alignment failure SHALL short-circuit to NO MEDIBLE with an explicit, differentiated
cause and SHALL NOT be conflated with RECHAZADO.

#### Scenario: Capture aligned successfully
- **GIVEN** a selected Golden Pattern and a production capture both containing the ArUco marker
- **WHEN** alignment runs and the homography re-projection error is <= 2.0 px (default config)
- **THEN** the system SHALL warp the capture into the pattern reference frame and proceed with ΔE2000 comparison

#### Scenario: No pattern selected
- **GIVEN** a production capture with no Golden Pattern selected
- **WHEN** contaminant detection runs
- **THEN** the system SHALL return NO MEDIBLE with cause "pattern not selected"

#### Scenario: Reference marker not found in capture
- **GIVEN** a selected Golden Pattern and a production capture in which no ArUco marker is detected
- **WHEN** alignment runs
- **THEN** the system SHALL return NO MEDIBLE with cause "reference marker not found in capture"

#### Scenario: Alignment error exceeds tolerance
- **GIVEN** a selected Golden Pattern and a production capture with a detected ArUco marker
- **WHEN** the homography re-projection error of the marker corners exceeds the configured tolerance (default > 2.0 px)
- **THEN** the system SHALL return NO MEDIBLE with cause "alignment error exceeds tolerance"

### Requirement: Illumination Normalization and Specular Handling

The system SHALL normalize illumination and SHALL detect/exclude specular
highlight pixels before computing ΔE, to avoid false contamination readings.

#### Scenario: Capture contains specular highlights
- **GIVEN** an inspection image with saturated highlight regions
- **WHEN** contaminant detection runs
- **THEN** the system SHALL exclude highlight pixels from the ΔE area calculation
- **AND** SHALL NOT count excluded pixels toward contaminated area

#### Scenario: Insufficient valid area after specular exclusion
- **GIVEN** a capture whose valid (non-specular) area is below 50% of the ROI area (default config)
- **WHEN** contaminant detection runs
- **THEN** the system SHALL return NO MEDIBLE with cause "specular area exceeds threshold (insufficient valid area)"
- **AND** SHALL NOT compute a contaminated-area percentage (to avoid dividing by a near-zero valid area)

### Requirement: Global Contaminated-Area Rule (AWS D1.1)

The system SHALL flag a joint as contaminated when the ΔE-deviant area covers
2.0% or more of the total valid inspected surface, per AWS D1.1. A pixel SHALL
be counted as deviant when its single scalar `ΔE2000(pixel_lab, pattern_mean_lab)`
is greater than or equal to `k·σ_ΔE` (default k=2.5), where `σ_ΔE` is the
capture-time-fixed value persisted with the pattern. The system SHALL NOT apply
independent per-channel Lab thresholds as the accept/reject rule. The area
threshold SHALL be configurable with default 2.0%.

#### Scenario: Global contamination exceeds threshold
- **GIVEN** a captured image and a selected Golden Pattern signature
- **WHEN** the area of pixels with `ΔE2000(pixel_lab, pattern_mean_lab) >= k·σ_ΔE` is >= 2.0% of total valid surface (default config)
- **THEN** the system SHALL return verdict RECHAZADO
- **AND** the verdict SHALL state "global area rule (AWS D1.1, threshold=2.0%)" as the fired rule

#### Scenario: Global contamination below threshold
- **WHEN** the ΔE-deviant area (pixels with `ΔE2000 >= k·σ_ΔE`) is < 2.0% of total valid surface
- **AND** no critical sub-zone rule fires
- **THEN** the system SHALL return verdict APROBADO

### Requirement: Critical Sub-Zone Rule Near Bevel

The system SHALL evaluate a configurable critical sub-zone near the bevel
independently of the global rule, defaulting to 0.5% contaminated-area
threshold within that sub-zone.

#### Scenario: Critical sub-zone exceeds threshold
- **GIVEN** the critical sub-zone near the bevel is defined for the capture
- **WHEN** the ΔE-deviant area within the sub-zone is >= 0.5% (default config) of the sub-zone area
- **THEN** the system SHALL return verdict RECHAZADO
- **AND** the verdict SHALL state "critical sub-zone rule (threshold=0.5%)" as the fired rule, even if the global rule did not fire

#### Scenario: Both rules fire
- **GIVEN** both global and critical sub-zone contamination exceed their thresholds
- **WHEN** the verdict is computed
- **THEN** the system SHALL report both fired rules in the verdict, not only one

### Requirement: Recalibration Policy Recording

The system SHALL record, per Golden Pattern, the recalibration policy applied
(e.g., manual trigger, lote change) and the date of last recalibration.

#### Scenario: Pattern recalibrated for a new lote
- **WHEN** a new lote is registered without a compatible existing pattern
- **THEN** the system SHALL require a new capture and SHALL record the recalibration event with date and reason
