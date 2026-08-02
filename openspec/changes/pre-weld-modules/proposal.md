# Proposal: Pre-Weld Inspection Modules + FastAPI/ONNX Platform

## Intent

Turn the Streamlit + `.pt` monolith into a publication-quality, device-agnostic
inspection platform. Add two classical-CV (no-ML) modules enforcing AWS D1.1
pre-weld acceptance, expose everything over a FastAPI + ONNX backend, upgrade
fichas with normative traceability, and retrain both YOLO models for stronger
published metrics. Goal: defensible, reproducible results credible in a paper.

## Scope

### In Scope
- **Module A — Contaminant detection**: golden-pattern chromatic signature (CIELAB ΔE2000 scalar vs pattern mean, deviant when ΔE2000 ≥ k·σ_ΔE against a capture-time-fixed σ_ΔE — NOT per-channel Lab bands; ArUco-homography alignment gate, illumination normalization, specular handling). Verdict at 2.0% global area (AWS D1.1) PLUS configurable critical sub-zone (default 0.5%); verdict states which rule fired. Golden Pattern managed/selectable per material-lote from UI; ficha records pattern id + capture date + recalibration policy.
- **Module B — V-groove metrology (Single-V only)**: grayscale→Gaussian→Canny→HoughLinesP, line clustering by angular separation (rotation-agnostic, min length), extrapolation to bevel vertex, angle via atan2, root gap from root-face edges, per-image calibration K from a known reference object. Acceptance: angle 55–65°, root gap 2.0–3.0 mm. Distinguishes RECHAZADO vs NO MEDIBLE.
- **NOT-MEASURABLE flow**: guided recapture with cause diagnosis; after 3 fails, manual inspector entry recorded as manual measurement.
- **Platform refactor**: FastAPI REST (surface YOLO, weld YOLO, Module A, Module B, ficha gen); YOLO→ONNX via ONNX Runtime; Streamlit refactored as API client; docker-compose runs `api` + `ui`.
- **Fichas**: downloadable formal PDF per joint — annotated images, values, thresholds, verdicts, AWS D1.1 refs, data provenance (auto vs manual).
- **YOLO retraining (MANDATORY)**: retrain both models (NEU-DET, GC10-DET, Kaggle Welding Defect); document before/after comparative metrics.
- **Testing**: introduce pytest — unit tests for both CV modules (synthetic fixtures), API integration tests, ONNX-vs-`.pt` parity check.

### Out of Scope
- U/J bevel geometries (Single-V only).
- React/Next frontend (future change; Sileo toast lib evaluated then). ONNX-first keeps this door open.
- Mobile-native / edge deployment (deferred; ONNX enables later).

## Capabilities

### New Capabilities
- `contaminant-detection`: golden-pattern CIELAB ΔE surface contamination verdict with global + critical-zone rules.
- `vgroove-metrology`: Single-V angle/root-gap measurement, calibration, RECHAZADO vs NO MEDIBLE.
- `measurement-recovery`: NOT-MEASURABLE guided recapture + manual-entry fallback.
- `inspection-api`: FastAPI REST surface exposing all inference + ficha endpoints.
- `onnx-inference`: YOLO ONNX export + ONNX Runtime serving with `.pt` parity.

### Modified Capabilities
- `welding-inspection`: surface/weld inference move behind API+ONNX; report generation upgraded to normative PDF fichas with provenance; deployment becomes `api`+`ui` services; models retrained.

## Approach

Layer the platform: extract inference and ficha logic into a FastAPI service; export YOLO to ONNX and serve via ONNX Runtime; refactor Streamlit into a thin API client. Build Modules A/B as pure, deterministic functions (unit-testable with synthetic fixtures) consumed by the API. Retraining runs as an isolated delivery slice producing documented before/after metrics. All acceptance thresholds trace to AWS D1.1 clauses in specs.

## Affected Areas

| Area | Impact | Description |
|------|--------|-------------|
| `app.py` | Modified | Split into FastAPI service + Streamlit client |
| `api/` (new) | New | FastAPI app, routers, ONNX runtime service |
| `modules/contaminant/` (new) | New | Module A classical CV |
| `modules/vgroove/` (new) | New | Module B classical CV |
| `fichas_config.py` | Modified | Normative PDF fichas + provenance |
| `models/*.pt` + `models/*.onnx` | Modified/New | Retrained weights + ONNX exports |
| `docker-compose.yml`, `Dockerfile` | Modified | `api` + `ui` services |
| `tests/` (new), `requirements.txt` | New/Modified | pytest, ONNX runtime, FastAPI |

## Risks

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Passive 2D metrology assumes perpendicular camera (industry uses laser triangulation) | High | Document assumptions/limits explicitly in spec/design for publication credibility |
| ±0.5 mm root-gap tolerance needs min px/mm resolution | High | Quantify required resolution + calibration K in spec/design; reject below threshold as NO MEDIBLE |
| Mandatory retraining extends apply phase (dataset prep, runs, metrics) | High | Isolate as its own delivery slice with defined deliverables |
| Monolith→API refactor is structurally significant | Med | Dedicate design attention; ONNX parity + API integration tests gate it |
| ΔE thresholds mis-tuned across lighting | Med | Illumination normalization + specular handling; per-lote golden pattern + recalibration policy |

## Rollback Plan

Refactor lands on a feature branch; original Streamlit monolith stays on `main`
until the `api`+`ui` compose stack passes parity and integration tests. Revert =
redeploy previous docker-compose. Original `.pt` weights retained alongside ONNX
so inference can fall back if ONNX parity fails.

## Dependencies

- ONNX Runtime, FastAPI, pytest, PDF generation lib (dev/runtime deps).
- Retraining datasets: NEU-DET, GC10-DET, Kaggle Welding Defect Object Detection.
- Reference object of known dimension present in each Module B capture.

## Success Criteria

- [ ] Modules A/B return AWS D1.1 verdicts with correct rule attribution and RECHAZADO/NO MEDIBLE distinction.
- [ ] FastAPI exposes all endpoints; Streamlit runs as API client; `api`+`ui` compose stack works.
- [ ] ONNX-vs-`.pt` parity check passes within tolerance.
- [ ] Both YOLO models retrained with documented before/after metrics.
- [ ] Formal PDF fichas include values, thresholds, verdicts, AWS D1.1 refs, and provenance.
- [ ] pytest suite (unit + integration + parity) green.

## Proposal question round

Executor could not ask interactively; these assumptions need user review before spec. Confirm or correct:
1. **PDF lib**: assume ReportLab/WeasyPrint (Python-native) for fichas — acceptable, or a preferred lib?
2. **Golden Pattern storage**: assume filesystem/DB per material-lote with id+capture-date metadata — is a persistence backend already expected, or file-based for now?
3. **Auth/multi-user**: API assumed open (no auth) for this change, matching current Streamlit — confirm no auth/permissions in scope.
4. **Retraining compute**: assume training runs happen outside CI (local/Colab/Kaggle GPU) and only artifacts + metrics land in-repo — confirm CI does not run training.
5. **px/mm minimum**: is there a known camera/capture setup to fix the minimum resolution threshold, or should the spec derive it from the ±0.5 mm tolerance generically?
