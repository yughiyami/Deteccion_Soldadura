# Measurement Recovery Specification

## Purpose

Guided recapture and manual-entry fallback flow for NO MEDIBLE outcomes
produced by classical-CV modules (contaminant detection, V-groove metrology),
ensuring every joint reaches a recorded verdict with clear provenance.

## Requirements

### Requirement: Guided Recapture on NO MEDIBLE

The system SHALL, on any NO MEDIBLE result, present the diagnosed cause and
guide the operator to recapture, rather than silently failing. The guided-recapture
UI SHALL display whatever module-specific cause string the failing module returns,
drawn from a stable cause-code taxonomy shared across all modules — the set of
causes is NON-EXHAUSTIVE and MAY grow as modules are added, so the UI SHALL NOT
hard-code a closed list. The current cause set, illustrative and not exhaustive, is:

- V-groove metrology (Module B): "image blurry", "reference object not found",
  "insufficient resolution", "bevel vertex not visible", "root-face edges not found".
- Contaminant detection (Module A): "pattern not selected", "reference marker not
  found in capture", "alignment error exceeds tolerance", "specular area exceeds
  threshold (insufficient valid area)".

(The Golden Pattern capture-time rejection "no ArUco marker in reference image" is a
pattern-creation error, NOT a NO MEDIBLE cause, and SHALL NOT appear in this flow.)

#### Scenario: First NO MEDIBLE result
- **GIVEN** a module returns NO MEDIBLE with a cause from the shared cause-code taxonomy
- **WHEN** the result is presented to the operator
- **THEN** the system SHALL display the module-provided cause string (e.g. "bevel vertex not visible", "image blurry", "insufficient resolution", "reference object not found", "root-face edges not found", "pattern not selected", "reference marker not found in capture", "alignment error exceeds tolerance", or "specular area exceeds threshold (insufficient valid area)") and prompt for recapture

#### Scenario: Module returns a newly added cause
- **GIVEN** a module returns NO MEDIBLE with a cause not previously enumerated in this spec
- **WHEN** the result is presented to the operator
- **THEN** the system SHALL display that module-provided cause string verbatim and prompt for recapture, without requiring a spec change to the closed list

### Requirement: Recapture Attempt Limit

The system SHALL allow up to 3 recapture attempts before offering manual
inspector entry.

#### Scenario: Attempts remain
- **GIVEN** fewer than 3 failed attempts have been recorded for this measurement
- **WHEN** the operator recaptures
- **THEN** the system SHALL re-run the module and increment the attempt count on failure

#### Scenario: Third attempt fails
- **GIVEN** 3 failed attempts have been recorded
- **WHEN** the third recapture also returns NO MEDIBLE
- **THEN** the system SHALL offer manual inspector entry as the next step

### Requirement: Manual Inspector Entry

The system SHALL allow the inspector to manually enter measurement values
after 3 failed automated attempts, and SHALL record the entry's provenance
as "manual" in the ficha.

#### Scenario: Inspector enters manual value
- **GIVEN** 3 failed automated attempts for a measurement
- **WHEN** the inspector submits a manual value
- **THEN** the system SHALL record the value in the ficha with provenance = manual
- **AND** SHALL apply the same acceptance rules (AWS D1.1 ranges/thresholds) to the manual value

#### Scenario: Manual entry attempted before 3 failures
- **GIVEN** fewer than 3 failed automated attempts
- **WHEN** the operator attempts to submit a manual value
- **THEN** the system SHALL reject the manual entry and require recapture first

### Requirement: Provenance Tracking

The system SHALL record, for every measurement in a ficha, whether its
provenance is "auto" (produced by a CV module) or "manual" (entered by an
inspector after exhausting automated attempts).

#### Scenario: Ficha generation includes provenance
- **WHEN** a ficha is generated for a joint
- **THEN** every contaminant and V-groove measurement SHALL show its provenance value (auto or manual)
