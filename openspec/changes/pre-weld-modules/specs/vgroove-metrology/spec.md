# V-Groove Metrology Specification

## Purpose

Classical-CV (no-ML) measurement of Single-V bevel geometry (included angle,
root gap) from a 2D image, using per-image calibration against a known
reference object, enforcing AWS D1.1 acceptance ranges and distinguishing
invalid measurements from rejected joints.

## Requirements

### Requirement: Single-V Scope

The system SHALL support Single-V bevel geometry only. U/J bevels are out of
scope for this capability.

#### Scenario: Non Single-V geometry requested
- **WHEN** a measurement is requested for a bevel type other than Single-V
- **THEN** the system SHALL reject the request as unsupported, distinct from NO MEDIBLE

### Requirement: Per-Image Calibration

The system SHALL compute a pixel-to-millimeter calibration factor K per
capture, derived from a known-dimension reference object visible in that
image. The system SHALL NOT reuse a calibration factor across captures.

#### Scenario: Reference object present and measurable
- **GIVEN** a capture containing a reference object of known real-world dimension
- **WHEN** metrology runs
- **THEN** the system SHALL derive K (px/mm) from the reference object for that specific capture

#### Scenario: Reference object not found
- **GIVEN** a capture without a detectable reference object
- **WHEN** metrology runs
- **THEN** the system SHALL return NO MEDIBLE with cause "reference object not found"

### Requirement: Minimum Resolution Threshold

The system SHALL derive a minimum resolution requirement generically from the
±0.5 mm measurement tolerance (default >= 5 px/mm) and SHALL reject captures
below this threshold as NO MEDIBLE, regardless of camera used.

#### Scenario: Calibrated resolution below threshold
- **GIVEN** a calibration K below the configured minimum (default 5 px/mm)
- **WHEN** metrology runs
- **THEN** the system SHALL return NO MEDIBLE with cause "insufficient resolution"
- **AND** SHALL NOT attempt angle/gap computation

### Requirement: Edge Detection and Line Extraction

The system SHALL detect bevel edges via grayscale conversion, Gaussian
blur, and Canny edge detection, then extract candidate lines via
HoughLinesP. Edge detection SHALL run on a joint ROI cropped from a
required capture-time bounding box (operator-drawn or a fixed UI capture
guide/frame) as the sole ROI source, so background, fixtures, and the ArUco
marker do not dominate the Otsu-derived threshold. Automatic coarse-detection
ROI is out of scope for this capability.

#### Scenario: Edges detected with sufficient contrast
- **WHEN** the capture has sufficient edge contrast at the bevel
- **THEN** the system SHALL extract Hough line segments as candidates for the V-groove edges

### Requirement: Line Clustering and Bevel-Vertex Extrapolation

The system SHALL cluster Hough segments into two groups by pairwise angular
separation between their orientation angles — grouping segments whose orientation
angles differ by more than a minimum threshold (default > 20°) into two clusters —
independent of absolute slope sign and agnostic to in-plane frame rotation, and
SHALL extrapolate the two fitted bevel-face lines to locate the bevel vertex (an
angle/position reference only, NOT the root gap; the root gap is measured separately
from the root-face edges). The system SHALL NOT use slope-sign as the primary
clustering criterion.

#### Scenario: Two angularly-separated clusters found
- **GIVEN** Hough segments forming two clusters whose orientation angles differ by more than the minimum angular separation (default > 20°) and with sufficient length
- **WHEN** clustering runs
- **THEN** the system SHALL extrapolate both clusters to compute the bevel vertex intersection point

#### Scenario: Bevel vertex not visible
- **GIVEN** the extrapolated lines do not converge within the visible frame or one cluster is absent
- **WHEN** clustering runs
- **THEN** the system SHALL return NO MEDIBLE with cause "bevel vertex not visible"

### Requirement: Angle Computation via atan2

The system SHALL compute the included bevel angle using atan2 between the
two clustered edge lines.

#### Scenario: Angle computed from valid clusters
- **GIVEN** two valid edge line clusters and a located bevel vertex
- **WHEN** angle computation runs
- **THEN** the system SHALL report the included angle in degrees using atan2

### Requirement: Acceptance Range — Included Angle (AWS D1.1)

The system SHALL accept a Single-V included angle between 55 and 65 degrees
(inclusive), configurable with this default range.

#### Scenario: Angle within range
- **WHEN** the computed included angle is between 55 and 65 degrees (default config)
- **THEN** the angle criterion SHALL pass

#### Scenario: Angle out of range
- **WHEN** the computed included angle is outside 55–65 degrees
- **THEN** the system SHALL return verdict RECHAZADO with rule "included angle out of AWS D1.1 range (55-65°)"

### Requirement: Root-Face Edge Detection for Gap Measurement

The root gap SHALL NOT be measured at the bevel lines' mathematical intersection
(the extrapolated vertex, which converges to a single zero-gap point and is used
only as an angle/position reference). Instead, using the approximate bevel vertex
as a band center, the system SHALL run a narrower edge search restricted to a band
of half-width `N` pixels centered on that vertex, where `N = max(K · margin_mm,
N_min_px)` — `margin_mm` a configurable millimeter margin (default 1.5 mm, scaled
to pixels via K) and `N_min_px` a documented pixel floor (default 15 px) so the band
does not collapse near the minimum-resolution limit and spuriously fail measurable
joints. Within this band the system SHALL search for two near-vertical edges
corresponding to the plate end-faces (root faces), DISTINCT from the bevel-face
clusters. Candidate root-face edges SHALL be near-vertical (within a configurable
tolerance of true vertical, default ±15°) AND SHALL NOT be collinear/continuous with
either bevel-face cluster, to avoid mistaking bevel-line pixels for root-face edges at
shallow bevel angles. If no valid root-face edges are found in the initial band, the
system SHALL widen the band once (×1.5) and retry before declaring failure. The root
gap SHALL be the horizontal pixel distance between the two detected root-face edges,
measured at the band's reference line (the horizontal scanline at the vertical midpoint
of the search band), converted to millimeters via the per-image calibration K.

#### Scenario: Root-face edges detected in band
- **GIVEN** an approximate bevel vertex and two near-vertical edges within the search band that are not collinear with either bevel-face cluster
- **WHEN** root-face edge detection runs
- **THEN** the system SHALL compute the root gap as the horizontal pixel distance between the two root-face edges converted to mm via K

#### Scenario: Root-face edges not found
- **GIVEN** the band search (including the single ×1.5 widening retry) finds fewer than two valid near-vertical, non-collinear root-face edges
- **WHEN** root-face edge detection runs
- **THEN** the system SHALL return NO MEDIBLE with cause "root-face edges not found"

### Requirement: Acceptance Range — Root Gap (AWS D1.1)

The system SHALL accept a root gap between 2.0 and 3.0 mm (inclusive),
configurable with this default range, computed via the Root-Face Edge Detection
requirement (horizontal separation of the two detected root-face edges converted
using the per-image calibration K), NOT from the bevel-line vertex intersection.

#### Scenario: Root gap within range
- **WHEN** the computed root gap (mm) is between 2.0 and 3.0 mm (default config)
- **THEN** the root-gap criterion SHALL pass

#### Scenario: Root gap out of range
- **WHEN** the computed root gap is outside 2.0–3.0 mm
- **THEN** the system SHALL return verdict RECHAZADO with rule "root gap out of AWS D1.1 range (2.0-3.0mm)"

### Requirement: RECHAZADO vs NO MEDIBLE Distinction

The system SHALL strictly distinguish RECHAZADO (a valid measurement outside
tolerance) from NO MEDIBLE (measurement could not be produced). Verdicts
SHALL NOT conflate the two.

#### Scenario: Valid measurement out of tolerance
- **GIVEN** a successfully computed angle and root gap
- **WHEN** either value is outside its acceptance range
- **THEN** the verdict SHALL be RECHAZADO, never NO MEDIBLE

#### Scenario: Measurement could not be produced
- **GIVEN** any failure in calibration, edge detection, clustering, or vertex extrapolation
- **WHEN** metrology runs
- **THEN** the verdict SHALL be NO MEDIBLE with an explicit cause, never RECHAZADO

### Requirement: Blurry Image Detection

The system SHALL detect insufficiently sharp captures and return NO MEDIBLE
with cause "image blurry" before attempting geometry extraction.

#### Scenario: Capture fails sharpness check
- **WHEN** the capture's sharpness metric is below the configured threshold
- **THEN** the system SHALL return NO MEDIBLE with cause "image blurry"
