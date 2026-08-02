# Tasks: Pre-Weld Inspection Modules + FastAPI/ONNX Platform

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~1360–1950 total across 8 slices |
| 400-line budget risk | High (aggregate); each slice individually Low-Medium except 4 |
| Chained PRs recommended | Yes |
| Suggested split | PR1(1a)→PR2(1b)→PR3(2)→PR4(3a)→PR5(3b)→PR6(4a)→PR7(4b)→PR8(5) |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending (ask user) |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: pending
400-line budget risk: Low-Medium per slice, High in aggregate

### Suggested Work Units

| Unit | Goal | Likely PR | Notes |
|------|------|-----------|-------|
| 1a | Module A + pytest scaffold | PR 1 | ~150-220 LOC; base=main or tracker |
| 1b | Module B | PR 2 | ~180-250 LOC; independent of 1a, can parallelize review |
| 2 | SQLite storage + recovery state machine | PR 3 | ~200-300 LOC; depends on 1a/1b cause taxonomy |
| 3a | FastAPI skeleton + storage wiring + workers-1 guard test | PR 4 | ~200-280 LOC; depends on 2 |
| 3b | ONNX export + session mgmt + parity harness | PR 5 | ~180-250 LOC; parallel-safe with 3a |
| 4a | Streamlit thin client + docker-compose api+ui | PR 6 | ~150-200 LOC; depends on 3a/3b |
| 4b | WeasyPrint PDF fichas + Dockerfile native deps | PR 7 | ~150-200 LOC; depends on 2, 3a |
| 5 | Retraining scripts + metrics docs | PR 8 | ~150-250 LOC; independent, can run any time after 1a/1b interfaces settle |

Slice 4 pre-split decision: YES — split into 4a (UI client + compose) and 4b
(PDF fichas + Dockerfile native deps). Rationale: design.md already flagged
4 as "near the ceiling" (~300-400) combining two structurally unrelated
concerns (HTTP client UI wiring vs. HTML/CSS template + native-lib packaging).
Same justification design.md used to split 1→1a/1b and 3→3a/3b applies here;
splitting keeps both new slices comfortably under 250 LOC with independent
verification (UI client is testable via mocked API responses; ficha generation
is testable via WeasyPrint output byte-checks) and avoids one oversized PR
covering both frontend logic and container packaging changes.

## Slice 1a: Module A (Contaminant Detection) — `modules/contaminant/`

Spec: `contaminant-detection`. Depends on: pytest scaffold (bundled here per cross-cutting note).

- [x] 1a.1 Create `tests/unit/`, `tests/integration/`, `tests/parity/` dirs + `conftest.py` + `pytest.ini`/`pyproject` pytest config (cross-cutting scaffold, lands with 1a).
- [x] 1a.2 Add synthetic fixture generator: patches with known contamination % + golden-pattern images with/without rendered ArUco marker (`tests/unit/fixtures/contaminant.py`).
- [x] 1a.3 RED: write failing tests for BGR→Lab conversion + specular mask exclusion (`tests/unit/test_contaminant_pipeline.py`). Cite: Illumination Normalization and Specular Handling scenarios.
- [x] 1a.4 GREEN: implement `modules/contaminant/color.py` (`to_lab`, `specular_mask`, `illumination_normalize` — L-shift only, per ADR).
- [x] 1a.5 RED/GREEN: implement `modules/contaminant/signature.py` — `compute_signature(pattern_pixels) -> pattern_mean_lab, per-channel stats, σ_ΔE` computed once. Cite: Statistical Golden Pattern Signature, scenario "Signature computed from reference capture".
- [x] 1a.6 RED/GREEN: implement `modules/contaminant/alignment.py` — ArUco detection + homography, reprojection-error tolerance gate (default 2.0px). Cite: Spatial Alignment via ArUco Homography, all 4 scenarios.
- [x] 1a.7 RED/GREEN: implement ΔE2000 scalar deviance rule (`modules/contaminant/delta_e.py`): `deviant = ΔE2000(pixel, pattern_mean_lab) >= k*σ_ΔE`, k=2.5 default. Cite: Global Contaminated-Area Rule.
- [x] 1a.8 RED/GREEN: morphology (`MORPH_OPEN` 3x3 + `MORPH_CLOSE` 5x5) on deviant mask.
- [x] 1a.9 RED/GREEN: min-valid-area gate (`valid_area < 0.50*ROI_area` → NO MEDIBLE). Cite: "Insufficient valid area after specular exclusion" scenario.
- [x] 1a.10 RED/GREEN: global 2.0% + critical sub-zone 0.5% rules with rule attribution list (both may fire). Cite: Global Contaminated-Area Rule + Critical Sub-Zone Rule Near Bevel, scenario "Both rules fire".
- [x] 1a.11 RED/GREEN: implement 4-branch NO MEDIBLE decision tree (pattern not selected / marker not found / alignment tolerance exceeded / insufficient valid area) returning `ContaminantResult` dataclass (verdict, cause, fired_rules, global_area_pct, critical_area_pct). Cite: Spatial Alignment scenarios + design Interfaces/Contracts.
- [x] 1a.12 REFACTOR: consolidate `modules/contaminant/__init__.py` public API (`inspect(capture, pattern) -> ContaminantResult`); docstring assumptions (Assumptions & Limits section).
- [x] 1a.13 Verify full synthetic fixture matrix passes (known % contamination above/below 2.0% and 0.5%; both-rules-fire case; each NO MEDIBLE cause).

**Size**: ~150-220 LOC. **Standalone PR**: Yes (design.md pre-split, confirmed).

## Slice 1b: Module B (V-Groove Metrology) — `modules/vgroove/`

Spec: `vgroove-metrology`. Depends on: pytest scaffold (1a.1, reused).

- [x] 1b.1 Add synthetic fixture generator: programmatically drawn V-groove images with known angle/gap + rendered ArUco markers (`tests/unit/fixtures/vgroove.py`), including noisy/rotated variants per Testing Strategy note.
- [x] 1b.2 RED/GREEN: blur gate via variance of Laplacian (`modules/vgroove/quality.py`). Cite: Blurry Image Detection.
- [x] 1b.3 RED/GREEN: ArUco detection + K (px/mm) calibration from known side length (`modules/vgroove/calibration.py`). Cite: Per-Image Calibration, both scenarios.
- [x] 1b.4 RED/GREEN: resolution gate K<5px/mm → NO MEDIBLE. Cite: Minimum Resolution Threshold.
- [x] 1b.5 RED/GREEN: ROI crop from required capture-time bounding box; grayscale→Gaussian→Canny(Otsu, ROI-scoped)→HoughLinesP (`modules/vgroove/edges.py`). Cite: Edge Detection and Line Extraction.
- [x] 1b.6 RED/GREEN: angular-separation line clustering (>20° threshold, rotation-agnostic, no slope-sign fallback) + bevel-vertex extrapolation (`modules/vgroove/clustering.py`). Cite: Line Clustering and Bevel-Vertex Extrapolation, both scenarios.
- [x] 1b.7 RED/GREEN: angle via `atan2` on fitted direction vectors + 55-65° acceptance range. Cite: Angle Computation via atan2 + Acceptance Range — Included Angle.
- [x] 1b.8 RED/GREEN: root-face edge detection in bounded band (`N = max(K*margin_mm, N_min_px=15)`), near-vertical ±15° tolerance, non-collinear-with-bevel check, single ×1.5 widen-retry (`modules/vgroove/root_face.py`). Cite: Root-Face Edge Detection for Gap Measurement, both scenarios.
- [x] 1b.9 RED/GREEN: root gap = horizontal distance at band's reference line, converted via K; 2.0-3.0mm acceptance range. Cite: Acceptance Range — Root Gap.
- [x] 1b.10 RED/GREEN: full NO MEDIBLE decision tree (blurry / no ArUco / low resolution / vertex not visible / root-face edges not found) + RECHAZADO vs NO MEDIBLE never-conflated invariant, returning `VGrooveResult`. Cite: RECHAZADO vs NO MEDIBLE Distinction, both scenarios.
- [x] 1b.11 REFACTOR: consolidate `modules/vgroove/__init__.py` public API (`inspect(capture, bbox) -> VGrooveResult`).
- [x] 1b.12 Verify fixture matrix: known angle/gap in-range and out-of-range cases, each NO MEDIBLE cause, shallow-bevel-angle root-face collinearity edge case, rotated-frame clustering case.

**Size**: ~180-250 LOC. **Standalone PR**: Yes (design.md pre-split, confirmed). Parallel-safe with 1a (no shared code beyond scaffold).

## Slice 2: SQLite Persistence + Measurement Recovery

Specs: `contaminant-detection` (patterns), `measurement-recovery`. Depends on: 1a, 1b (cause-string taxonomy).

- [x] 2.1 Design + write `api/storage/schema.sql`: `schema_version`, `patterns(id, material, lote, capture_date, signature_json, recal_policy, recal_date)`, `fichas(joint_id, created_at, pdf_path, payload_json)`, `measurements(id, joint_id, kind, provenance, value_json, verdict, fired_rules, cause, created_at)`, `recapture_attempts(measurement_id, attempts, last_cause, unlocked_manual, updated_at)`.
- [x] 2.2 Implement `api/storage/db.py`: connect with WAL mode + `busy_timeout`, process-wide `threading.Lock` wrapping every write. Cite: SQLite concurrency ADR.
- [x] 2.3 Implement `api/storage/migrations.py`: `schema_version` table + ordered idempotent SQL steps.
- [x] 2.4 RED/GREEN: pattern CRUD with capture-time ArUco-rejection (no marker → reject, do not persist). Cite: Golden Pattern Management, both scenarios; Statistical Golden Pattern Signature scenario.
- [x] 2.5 RED/GREEN: atomic `UPDATE recapture_attempts SET attempts=attempts+1, last_cause=? WHERE measurement_id=?` (no read-then-write), parameterized queries only. Cite: measurement-recovery state machine (design.md).
- [x] 2.6 RED/GREEN: recapture state machine — 3-attempt limit, `unlocked_manual` flag at attempts==3, manual endpoint logic rejects unless unlocked (409). Cite: Recapture Attempt Limit + Manual Inspector Entry, all 4 scenarios.
- [x] 2.7 RED/GREEN: provenance tagging on measurement writes (auto/manual). Cite: Provenance Tracking.
- [x] 2.8 Implement server-side UUID generation + regex format validation before any path/DB use (no client-supplied IDs). Cite: Identifier handling ADR.
- [x] 2.9 Verify: concurrent-write stress test (multiple threads writing via the lock) does not raise `SQLITE_BUSY` and does not lose updates.

**Size**: ~200-300 LOC. **Standalone PR**: Yes. Depends on 1a/1b for cause-string vocabulary only (no code dependency).

## Slice 3a: FastAPI Skeleton + Storage Wiring

Spec: `inspection-api`. Depends on: 2 (storage), 1a/1b (module interfaces).

- [x] 3a.1 Scaffold `api/main.py`, `api/routers/{inference,contaminant,vgroove,patterns,fichas,recovery}.py`, `api/services/*.py`, `api/schemas/*.py`.
- [x] 3a.2 RED/GREEN: `POST /inference/surface`, `POST /inference/weld` router stubs wired to a placeholder service (real ONNX wiring in 3b). Cite: Surface/Weld YOLO Endpoint scenarios.
- [x] 3a.3 RED/GREEN: `POST /contaminant?pattern_id=` wired to `modules/contaminant`. Cite: Module A (Contaminant Detection) Endpoint scenario.
- [x] 3a.4 RED/GREEN: `POST /vgroove` wired to `modules/vgroove`. Cite: Module B (V-Groove Metrology) Endpoint scenario.
- [x] 3a.5 RED/GREEN: `POST /patterns`, `GET /patterns?material=&lote=` wired to storage, capture-time ArUco-rejection returns HTTP 422. Cite: Golden Pattern Management Endpoints, all 3 scenarios.
- [x] 3a.6 RED/GREEN: `POST /recovery/{measurement_id}/attempt`, `POST /recovery/{measurement_id}/manual` wired to Slice 2 state machine.
- [x] 3a.7 Confirm no auth middleware present anywhere in `api/`. Cite: No Authentication requirement.
- [x] 3a.8 Sync `def` endpoints throughout (not async), per ADR — verify no `async def` route handlers introduced.
- [x] 3a.9 RED/GREEN: integration test asserting `docker-compose.yml` api service command includes `--workers 1` (config-guard test per Round 6 review). Cite: Testing Strategy "config guard" row.
- [x] 3a.10 Version-pin new platform deps in `requirements.txt`: `fastapi`, `onnxruntime`, `pytest`, `weasyprint`, `pydantic`, `python-multipart` (currently unpinned — judgment-day residual SUGGESTION).
- [x] 3a.11 Verify: `TestClient` integration tests hit every router with multipart uploads against a temp SQLite DB.

**Size**: ~200-280 LOC. **Standalone PR**: Yes (design.md pre-split, confirmed).

### 3a.9 — `--workers 1` single source of truth (load-bearing for Slice 4a)

`docker-compose.yml` has no `api` service yet (it arrives in 4a.4), so the guard
was anchored on the artifact that service will invoke:

| Artifact | Role |
|---|---|
| `docker/api-entrypoint.sh` | **The single source of truth.** Contains exactly one uvicorn line: `exec uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1`. |
| `api/runtime.py` | The same command as parsed Python constants (`API_WORKERS`, `UVICORN_COMMAND`, `ENTRYPOINT_PATH`). |
| `tests/integration/test_api_workers_guard.py` | Asserts the script exists, says `--workers 1`, does not drift token-for-token from `api/runtime.py`, and that `docker-compose.yml` declares no non-1 worker count anywhere. |

**Slice 4a MUST wire the `api` service as `command: ["/app/docker/api-entrypoint.sh"]`**
(and make the script executable / COPY-ed in the image) rather than repeating the
uvicorn flags. The guard's last test currently `skip`s while no `api` service
exists and starts enforcing that delegation the moment 4a adds one.

### 3a — deviations recorded during apply

1. **Golden-pattern reference assets.** The Slice 2 `patterns` table stores the
   signature but neither the reference IMAGE (which Module A's ArUco homography
   needs on every production capture) nor the ROI / critical-zone rectangles.
   Rather than reopen the Slice 2 schema, `api/services/pattern_service.py`
   writes `<data_dir>/patterns/<pattern_id>.{png,json}` beside the database.
   Filenames are format-validated server-minted UUIDs (ADR "Identifier
   handling").
2. **`joint_id` is an optional form field.** `/contaminant` and `/vgroove` mint a
   `joint_id` when none is supplied and validate it as a UUID when one is echoed
   back, so a client can group several measurements on one joint without any
   client-supplied identifier reaching a path or a query.
3. **`GET /fichas/{joint_id}.pdf` is mounted and returns 501.** The URL contract
   and the `joint_id` format gate are fixed now; Slice 4b replaces the body only.
4. **`httpx` and `pyyaml` added to `requirements.txt`** alongside the six pins
   listed in 3a.10 — they are what `TestClient` and the config guard run on.

## Slice 3b: ONNX Export + Runtime + Parity

Spec: `onnx-inference`. Parallel-safe with 3a (integrate at review time); depends on retrained/current `.pt` weights existing.

- [x] 3b.1 Export script: `YOLO(pt).export(format='onnx', opset=12, dynamic=False, imgsz=640)` for both surface and weld models.
- [x] 3b.2 Implement `api/services/onnx_service.py`: one shared `ort.InferenceSession` per model (CPUExecutionProvider), `SessionOptions.intra_op_num_threads` capped (2-4).
- [x] 3b.3 Implement pre/post-processing mirroring Ultralytics (letterbox 640, /255, NCHW, NMS at same conf/iou).
- [x] 3b.4 Implement `INFERENCE_BACKEND` env / per-model flag to select `.pt` fallback manually (not automatic). Cite: .pt Fallback Retention scenario.
- [x] 3b.5 Wire real ONNX inference into 3a's `/inference/surface`, `/inference/weld` routers.
- [x] 3b.6 Build fixed 30-image parity test set + `tests/parity/test_onnx_parity.py`: IoU>=0.5, score delta<=0.02, box-corner delta<=2px; failing comparison fails test explicitly. Cite: ONNX-vs-.pt Parity Requirement, both scenarios.
- [x] 3b.7 Handle Dockerfile OpenCV package-conflict fix: `pip install -r requirements.txt && pip uninstall -y opencv-python opencv-python-headless`, plus `cv2.aruco` import smoke-check step (this is the "verified-workable fix" from design.md, load-bearing for both CV modules' ArUco calls).
- [x] 3b.8 Verify: parity test passes on both models against current weights (pre-retraining baseline).

**Size**: ~180-250 LOC. **Standalone PR**: Yes (design.md pre-split, confirmed).

### 3b.8 — parity baseline measured against the current (pre-retraining) weights

Command: `pytest tests/parity -s`. Both models pass with the design ADR's
tolerances (IoU >= 0.5, score delta <= 0.02, box-corner delta <= 2 px):

| Model | Images | `.pt` detections | Worst IoU | Worst score delta | Worst corner delta |
|---|---|---|---|---|---|
| surface | 30 | 225 | 0.999988 | 2.205e-06 | 1.465e-03 px |
| weld | 30 | 130 | 0.999984 | 1.907e-06 | 4.883e-04 px |

Zero unmatched detections on either side. The measured drift is four orders of
magnitude inside the tolerance, i.e. pure FP32 accumulation-order noise — which
is what the ADR predicted. Slice 5 re-runs this identical set (task 5.7) against
the retrained exports; a regression there is a model/export problem, not a
tolerance problem.

`INFERENCE_BACKEND` is therefore NOT set anywhere: ONNX is the live path for
both models.

### 3b — deviations recorded during apply

1. **Parity image set: deterministic crops of the committed training mosaics.**
   No 30-image evaluation dataset is checked in, and the training corpora are
   not committed. The set is built from the 12 Ultralytics batch sheets per
   model in `docs/images/{surface,welding}_batch/` — real images from each
   model's own distribution — enumerated crop-major (12 full sheets, 12
   top-left quadrants, 6 top-right) by `tests/parity/images.py`. Rationale:
   synthetic images produce zero detections on both backends and a vacuously
   passing comparison, so `test_the_parity_set_is_not_vacuous` fails if the set
   ever stops exercising real detections. Crops also cover two source
   resolutions (1920 px and 960 px), which is where a letterbox mismatch hides.
2. **The `.pt` backend runs with `rect=False`.** Ultralytics' predict default
   (`rect=True`) letterboxes a non-square frame only to the next multiple of 32
   (1008x1920 -> 352x640), while a `dynamic=False` ONNX export is fixed at
   640x640. Left at the default, parity failed with score deltas up to 0.11 and
   corner deltas up to 11.6 px — two different input tensors, not an ONNX bug.
   Forcing the square letterbox is also correct for the fallback itself: the two
   backends must answer the same question in production.
3. **`InferenceResponse.backend` can now be `"mixed"`.** A per-model override
   (`INFERENCE_BACKEND_SURFACE=pt`) puts the two models on different engines, so
   the router resolves the backend PER MODEL via `resolve_backend(service,
   model)`. The route signatures and the response schema are unchanged; Slice
   3a's flat `backend` attribute is still honoured for services that only have
   it (its test double still passes untouched).
4. **`tests/integration/test_api_inference.py` asserts `backend == "onnx"`**
   instead of `"placeholder"`. That is the one Slice 3a assertion 3b changes,
   and it changes because it is now TRUE — the default provider really runs ONNX
   Runtime. Response shape untouched.
5. **`tests/**/__init__.py` markers added.** `ultralytics` ships its own
   top-level `tests` package into site-packages; without regular-package markers
   our `tests` tree is only a namespace package and loses the resolution race,
   breaking `from tests.unit.fixtures import ...` with `No module named
   'tests.unit'`. This bites the Linux `api` container too, since
   `requirements.txt` installs `ultralytics`.
6. **A missing export is a 503, never an automatic `.pt` swap**
   (`ModelNotAvailableError`). Judgment Day's ruling: only a human who has read
   a parity failure moves a model onto `.pt`.
7. **`models/*.onnx` un-ignored** in `.gitignore` (it globbed `*.onnx`). ONNX is
   the primary serving path, so the exports are artifacts, not build output.
8. **design.md's OpenCV fix was WRONG and has been corrected against a real
   build.** Implemented verbatim (`pip install` + `pip uninstall -y
   opencv-python opencv-python-headless`), the `cv2.aruco` smoke check FAILED
   the `docker build`: all three wheels share one `cv2/` directory, so
   uninstalling the bare wheel deletes files that by then belong to
   `opencv-contrib-python`, leaving a cv2 that imports and has no `aruco` — the
   very runtime failure the fix was written to prevent. The build-verified step
   adds a `--force-reinstall --no-deps` of contrib (version read from
   `requirements.txt`, not duplicated) so contrib is the last writer. Full
   measured evidence is in design.md, "Slice 3b empirical correction".
9. **Dockerfile guard test added** (`tests/integration/test_dockerfile_opencv_guard.py`),
   mirroring 3a's `--workers 1` config-guard precedent: it asserts the uninstall
   and the `cv2.aruco` smoke check live in the SAME `RUN` layer as the install.
   The Dockerfile still builds only the Streamlit monolith — the api/ui split is
   4a's job and was left alone.

## Slice 4a: Streamlit Thin Client + docker-compose

Spec: `welding-inspection` (Deployment requirement). Depends on: 3a, 3b.

- [x] 4a.1 Refactor `app.py` into a thin HTTP client: remove local model loading, CV calls, and DB access; call `api` endpoints via HTTP multipart.
- [x] 4a.2 Wire UI capture-time bounding-box guide (Module B ROI) and pattern selection (Module A) as client-side form inputs calling `/patterns`, `/vgroove`, `/contaminant`.
- [x] 4a.3 Wire NO MEDIBLE guided-recapture UI: display module-provided cause string verbatim (no hard-coded closed list), call `/recovery/{id}/attempt` and `/recovery/{id}/manual`. Cite: Guided Recapture on NO MEDIBLE, both scenarios.
- [x] 4a.4 Update `docker-compose.yml`: `api` + `ui` services, api command with `--workers 1`. Cite: Deployment scenario.
- [x] 4a.5 Verify: `docker-compose up --build` reaches both services; `ui` at `http://localhost:8501` calls `api` for all inference/ficha operations, no local inference remains in `ui` container.

**Size**: ~150-200 LOC. **Standalone PR**: Yes — pre-split from design.md's monolithic Slice 4 (rationale in forecast above).

### 4a.2 — the ROI variant chosen: FIXED CAPTURE GUIDE (not a drawable canvas)

`vgroove-metrology` and design.md step 4 allow either "operator-drawn" or "a
fixed UI capture guide the joint must be placed within". This slice ships the
GUIDE (`ui/capture_guide.py`), with one operator control: the guide's size as a
fraction of the frame (default 60% x 50%, centred). Reasons, in operator terms:

1. A drawable canvas (`streamlit-drawable-canvas`) is a bundled JS component
   with its own Streamlit-version compatibility window — the only such
   dependency in an otherwise pure-Python ui image whose entire point is being
   thin, and one more thing to re-verify on every Streamlit bump.
2. A drawn box needs display->native coordinate rescaling. A wrong factor does
   not crash; it crops the wrong region and Module B answers "bevel vertex not
   visible". That is a NO MEDIBLE the operator cannot diagnose and would burn
   recapture attempts on.
3. A fixed frame makes captures COMPARABLE: same ROI fraction, same ROI-scoped
   Otsu histogram support, capture after capture.
4. It matches the design's existing posture — the ArUco marker is already a
   physical operator-placed reference; "align the joint inside the red frame" is
   the same shop-floor gesture, done while looking at the part.

The box is computed by a pure function (`guide_bbox`) and unit-tested without
Streamlit; the UI only draws the rectangle over the preview with Pillow.

### 4a — deviations recorded during apply

1. **`Dockerfile` is now the `api` image; `Dockerfile.ui` is new.** Two files
   rather than one multi-stage build: the images share no python dependencies
   worth a common stage (api ~2 GB of onnxruntime + opencv-contrib +
   ultralytics, ui = Streamlit + httpx), a shared base would only hand the ui
   the api's `requirements.txt` — exactly the coupling this slice removes — and
   Slice 3b's OpenCV guard asserts there is exactly ONE `pip install` RUN in
   `Dockerfile`, which stays meaningful only while that file builds one image.
   Verified against the built image: `deteccion_soldadura-ui` has
   `httpx/pandas/pillow/streamlit` and nothing else; `import cv2`,
   `onnxruntime`, `ultralytics`, `torch`, `weasyprint` and `fastapi` all raise
   `ModuleNotFoundError` inside it.
2. **`requirements-ui.txt` added and pinned** (streamlit, httpx, pillow,
   pandas). `httpx` was already pinned in Slice 3a, so the client adds no new
   dependency to the platform; the ui image never installs `requirements.txt`.
3. **`INSPECTION_API_PUBLIC_URL` added.** The ficha PDF is a link the OPERATOR'S
   BROWSER follows, and `http://api:8000` only resolves inside the compose
   network. The client keeps calling the service name for every request and
   renders `ficha_url` from the published address (compose sets
   `http://localhost:8000`). Without this the Slice 4b download link would 404
   in the browser on day one.
4. **New guard test** `tests/integration/test_ui_thin_client_guard.py`, same
   shape as 3a's `--workers 1` and 3b's OpenCV guards: it AST-parses `app.py`
   and `ui/*.py` for forbidden imports (`cv2`, `ultralytics`, `onnxruntime`,
   `sqlite3`, `torch`, `weasyprint`, `api`, `modules`) and asserts the compose
   topology and the ui requirement set. Re-adding local inference "just for a
   preview" fails the build.
5. **`3a.9`'s skipped test now enforces.** `test_compose_api_service_delegates_to_the_entrypoint`
   runs green: the api service is `command: ["/app/docker/api-entrypoint.sh"]`
   and no uvicorn flag is repeated in compose.
6. **The old `welding-app` service is gone**, along with the `.:/app` bind mount
   that shadowed the image's contents. The api owns a named `api-data` volume
   for the SQLite DB and pattern assets; the ui mounts nothing.
7. **Streamlit's simulated metrics were deleted, not ported.** The Slice 3a/3b
   endpoints return real measurements, so the `np.random.uniform` "dummy"
   geometry/defectology values the monolith invented had no thin-client
   equivalent and were removed rather than reproduced client-side.

### 4a.5 — verification actually run (Docker 29.5.3, Compose v5.1.4)

| Check | Result |
|---|---|
| `docker compose build ui` / `build api` | both exit 0; api layer cache preserved the 3b OpenCV fix |
| `docker compose up --build -d` | `welding-api` Up (healthy), `welding-ui` Up; ports 8000/8501 published |
| `curl http://localhost:8000/health` | `200 {"status":"ok","workers":1}` |
| `curl http://localhost:8501` and `/_stcore/health` | `200` / `200` |
| ui container import guard | `cv2`, `onnxruntime`, `ultralytics`, `torch`, `weasyprint`, `fastapi` all absent |
| Streamlit script render (`AppTest`, in-container, live API) | no exception; sidebar health button returns "API OK (workers=1)"; the pattern selectbox is populated from `GET /patterns` |
| End-to-end via `ui.api_client` inside `welding-ui` | `POST /patterns` -> 201; `GET /patterns` -> the new id; no-marker reference -> `HTTP 422: no ArUco marker in reference image — pattern not stored`; `POST /contaminant` -> RECHAZADO, global 5.44%, rule "global area rule (AWS D1.1, threshold=2.0%)"; no-marker capture -> NO MEDIBLE, cause `'reference marker not found in capture'`; 3x `POST /recovery/{id}/attempt` -> attempts 1,2,3 with `unlocked_manual` flipping true at 3; `POST /recovery/{id}/manual` -> APROBADO, provenance `manual` |
| `pytest tests/unit tests/integration tests/parity` | 440 passed (398 before this slice, 42 new; zero regressions) |

## Slice 4b: WeasyPrint PDF Fichas + Native Deps

Spec: `welding-inspection` (Technical Report Generation), `inspection-api` (Ficha Generation Endpoint). Depends on: 2 (fichas table), 3a (endpoint), 3b (annotated-image artifacts).

- [x] 4b.1 Create `api/templates/ficha.html` (Jinja): Trazabilidad/Geometría/Defectología/Dimensionalidad sections.
- [x] 4b.2 RED/GREEN: `api/services/ficha_service.py` renders template with annotated images (by `data/artifacts/<joint_id>/` path), measured values vs thresholds, fired-rule attribution, NO MEDIBLE cause/diagnosis, provenance badges, AWS D1.1 clause refs.
- [x] 4b.3 Wire `GET /fichas/{joint_id}.pdf` to WeasyPrint render + persist `pdf_path`/`payload_json` to `fichas` table. Cite: Ficha Generation Endpoint scenario; Technical Report Generation, both scenarios.
- [x] 4b.4 Update `Dockerfile` (api service only): add Pango/Cairo/GDK native libs for WeasyPrint; confirm `ui` container has no PDF deps.
- [x] 4b.5 Verify: generated PDF byte-check (non-empty, valid PDF header) + presence of provenance and rule-attribution strings in rendered HTML before PDF conversion; run inside Linux `api` container per Testing Strategy execution-environment note.

**Size**: ~150-200 LOC. **Standalone PR**: Yes — pre-split from design.md's Slice 4.

### 4b.5 — verification actually run (Docker 29.5.3, `deteccion_soldadura-api` rebuilt)

The design's execution-environment note applies literally here: WeasyPrint is
NOT installed on this Windows host (`ModuleNotFoundError: weasyprint`), so every
PDF assertion runs in the Linux `api` container.

| Check | Where | Result |
|---|---|---|
| `docker compose build api` (new apt layer) | host | exit 0; `OpenCV 4.10.0 with cv2.aruco OK` still printed, i.e. the 3b fix survived the layer change |
| `pytest tests/unit/test_ficha_template.py tests/integration/test_api_fichas.py tests/integration/test_dockerfile_weasyprint_guard.py` | **container** | **36 passed, 0 skipped** |
| same three files | host | 30 passed, 6 skipped (the 6 PDF tests skip; every template assertion still runs) |
| Real `write_pdf()` bytes | container | 26 500 bytes, header `%PDF-1.7`, trailer `%%EOF`, 2 pages, sha256 `7c90d05b81ad…` |
| Text extracted from those bytes (`pypdf`, installed ad hoc in a throwaway run) | container | `Trazabilidad`, `Geometría`, `Defectología`, `Dimensionalidad`, `RECHAZADO`, `APROBADO`, `AWS D1.1`, `5.44 %`, `60.00`, `2.50 mm`, `global area rule` all present in the rendered document |
| HTML render asserted separately, BEFORE conversion | container + host | provenance (`auto`/`manual`), both fired-rule strings verbatim, the NO MEDIBLE cause, and every measured value present |
| Annotated image really embedded | container | the same ficha rendered twice: `/Image` XObject absent without the file, present with it (proves `libgdk-pixbuf` decoded it instead of WeasyPrint silently dropping it) |
| `pytest tests/unit tests/integration tests/parity` | host | 470 passed, 6 skipped (440 before this slice, 36 new of which 6 need WeasyPrint; zero regressions) |
| `pytest tests/unit tests/integration tests/parity` | **container (canonical)** | **476 passed, 0 skipped** — parity included |

Provenance renders as `AUTO`/`MANUAL` in the PDF text layer because the badge
CSS is `text-transform: uppercase`; the HTML carries the storage vocabulary
(`auto`/`manual`) verbatim, which is what task 4b.5 asks to assert pre-conversion.

### 4b — deviations recorded during apply

1. **NOTHING WRITES ANNOTATED IMAGES YET — real gap, reported not hidden.**
   `data/artifacts/<joint_id>/` is reserved by `api/settings.py` and by the ADR
   "Annotated-image location", and Slice 3a's `POST /contaminant` / `POST
   /vgroove` responses were specified to return an "annotated URL" — but neither
   Slice 3a's `inspection_service` nor Slice 3b's `onnx_service` ever produces or
   persists an annotated frame, and no response schema carries such a URL. So
   4b implements and tests the READER (`ficha_service.collect_images` +
   the template's image block, verified against a real PNG written into the
   artifacts directory by the test) and every generated ficha today prints
   "Sin imágenes anotadas disponibles para esta junta." Producing the overlays
   is a missing piece of 3a/3b, not of 4b; it needs its own task.
2. **AWS references name the standard and the requirement area, NOT a clause
   number.** No clause numbers exist anywhere in this repository:
   `fichas_config.py` only lists "AWS D1.1" in a norm dropdown and the modules'
   rule strings name the standard. Clause numbering also changed between D1.1
   editions, so minting a "§5.15" here would put a citation an inspector may
   repeat into a signed document on no authority. `ficha_service` therefore
   defines four references (limpieza / ángulo incluido / abertura de raíz /
   tolerancia dimensional) and the ficha footer states that the clause numbers
   depend on the project's edition and require the responsible inspector's
   confirmation. Filling exact numbers later is one line per entry.
3. **Section content is Modules A/B's real measurements, not `fichas_config.py`'s
   field list.** The four SECTION names come from that file (and from the spec);
   the FIELDS do not, because they describe a post-weld bead (ancho, refuerzo,
   ángulos de mojado, poros…) produced by code that never existed — Slice 4a
   already deleted those `np.random` placeholders rather than porting them.
   Mapping used: Trazabilidad = one audit line per measurement (id, timestamp,
   provenance, verdict, full rule list, cause); Defectología = Module A's global
   and critical-sub-zone contaminated area; Geometría = Module B's included
   angle; Dimensionalidad = Module B's root gap plus the capture's px/mm
   calibration K.
4. **`api/storage/fichas.py` UPSERTs on `joint_id`.** Slice 2 made `joint_id` the
   PRIMARY KEY, so one joint has one current ficha and a re-download refreshes
   it. The audit trail is `measurements` (append-only, every NO MEDIBLE and its
   cause included); the ficha is a RENDERING of that trail, and `payload_json`
   snapshots exactly what was rendered.
5. **A missing native stack is a 503, not a 500.** `PdfEngineUnavailableError`
   (registered in `api/errors.py`) fires when WeasyPrint or its libraries cannot
   be loaded — the request and the template are fine, the deployment is not.
   This is also what lets `test_the_endpoint_no_longer_returns_501` run on the
   bare Windows host.
6. **`jinja2==3.1.6` pinned in `requirements.txt`.** Nothing else in the stack
   declares Jinja2 as a hard dependency, so an unpinned transitive copy could
   disappear on a rebuild and take ficha rendering with it.
7. **`autoescape=True`, literally, not `select_autoescape(...)`.** The selector
   returns a callable that decides per template name, which makes the invariant
   unassertable and would stop escaping if the template were ever loaded under a
   different extension. `cause` and `fired_rules` are module free text — this is
   the injection surface a Judgment Day round flagged, and
   `test_free_text_from_a_module_is_escaped_not_interpolated` keeps it theoretical.
   Image `src` is a bare filename resolved against a server-owned `base_url`;
   `normalize_images` DROPS (never repairs) any name with a separator, a `..`, or
   a suffix outside `.png/.jpg/.jpeg`.
8. **`fonts-dejavu-core` added alongside Pango/Cairo/GDK.** With no font
   installed WeasyPrint still emits a valid PDF — of empty boxes. The guard test
   `tests/integration/test_dockerfile_weasyprint_guard.py` treats it as a
   required package like the libraries.
9. **`libcairo2` is installed although WeasyPrint ≥ 53 renders through pydyf,
   not cairo.** Kept because the design ADR names it explicitly and because
   gdk-pixbuf links against it; documented in the Dockerfile so a future reader
   does not mistake it for a live dependency of `write_pdf()`.

## Slice 5: Model Retraining

Spec: `welding-inspection` (Mandatory Model Retraining). Independent; interfaces frozen once 1a/1b/3b land, but can start any time.

- [x] 5.1 Pin dataset versions/splits for reproducible comparison: GC10-DET + NEU-DET (surface), Kaggle Welding Defect Object Detection (weld); document exact version/commit/split in `docs/metrics.md`.
- [x] 5.2 Extend `train_surface_model.py` for per-model dataset assignment (surface = GC10-DET/NEU-DET classes only).
- [x] 5.3 Extend `train_model.py` for weld dataset (Kaggle Welding Defect classes only).
- [ ] 5.4 **BLOCKED — pending user decision.** Run both training jobs outside CI (local/Colab/Kaggle GPU); commit resulting `.pt` weights + re-export ONNX (re-run 3b.1 export for new weights).
- [ ] 5.5 **BLOCKED — pending 5.4.** Document before/after metrics table (mAP50, mAP50-95, P, R per class) in `docs/metrics.md`. Cite: Mandatory Model Retraining scenario "Retraining completed".
- [x] 5.6 Verify CI config performs no training step, only tests against committed artifacts. Cite: "CI does not run training" scenario.
- [ ] 5.7 **BLOCKED — pending 5.4.** Re-run 3b's parity test against retrained weights' new ONNX exports.

**Size**: ~150-250 LOC (scripts + docs; excludes weight binaries). **Standalone PR**: Yes.

### 5.1-5.3, 5.6 — what actually landed (scaffolding only, no training run)

Tasks 5.4/5.5/5.7 need a multi-hour supervised GPU job, several GB of downloads
and a maintainer decision (see the weld taxonomy conflict below). They were NOT
attempted. What this slice delivers is everything that makes running them later
a one-command action, plus the guards that stop the wrong run:

| Artifact | Role |
|---|---|
| `training/dataset_config.py` | Per-model dataset assignment as a validated schema. A cross-dataset class merge is UNEXPRESSIBLE: no remapping field exists, `class_map`/`merge_into` are rejected by name, and the single `finetune` stage's dataset must declare exactly the `serving_taxonomy`. |
| `training/configs/{surface,weld,weld-roboflow-legacy}.yaml` | The three assignments, with `version: null # TO BE FILLED IN AT TRAINING TIME`. |
| `training/runner.py` | Shared CLI, VOC->YOLO converter (moved out of `train_surface_model.py`), stage execution, publish-to-`model_catalog`-path. Every heavy import is lazy so `--dry-run` works on a host with no `ultralytics`. |
| `train_surface_model.py` / `train_model.py` | `--dataset-config`, `--stages`, `--epochs`, `--batch`, `--device`, `--data-root`, `--dry-run`, `--require-pinned`, `--no-publish`. |
| `docs/metrics.md` | Dataset Provenance (5.1), Class Taxonomy Handling, Before/After tables (5.5 placeholders), CI and Training (5.6). |
| `scripts/run_retraining.md` | The 8-step runbook for 5.4/5.5/5.7. |
| `tests/unit/test_training_dataset_config.py`, `tests/unit/test_training_cli.py`, `tests/integration/test_no_ci_training_guard.py` | 33 tests: schema invariants, CLI/plan behaviour, and the CI guard. No test trains anything. |

**5.1 is half-done by construction.** The ASSIGNMENT is pinned and encoded; the
exact version/commit/split HASHES are blank placeholders because no dataset has
been downloaded in this repository. Fabricating them would produce a document
that looks auditable and is not. `--require-pinned` exits 1 while they are blank.

**NEU-DET is PRETRAINING/AUGMENTATION ONLY, never merged.** Its 6 hot-rolled
classes are not nested in GC10-DET's 10 (only `Inclusion` is nominally shared),
so a single-head run needs a lossy mapping — the exact "forced merge that would
collapse incompatible labels" design.md rejects. The non-lossy alternative, a
16-class union head, is also rejected: the `welding-inspection` scenario
"Operator uploads a base-material image" enumerates the ten GC10-DET names as
what the system SHALL report, so widening the served list is a spec change, not
a training detail. NEU-DET therefore trains the backbone and its detection head
is discarded before the GC10-DET fine-tune. Asserted, not just documented, by
`test_neu_det_is_pretraining_only_and_never_reaches_the_served_labels`.

**5.6 verified: there is no CI pipeline.** No `.github/workflows/`,
`.gitlab-ci.yml`, `.circleci/`, `azure-pipelines.yml` or `Jenkinsfile`, so the
"CI does not run training" invariant is trivially true. Recorded in
`docs/metrics.md` ("CI and Training", including what a future CI config MUST NOT
contain) and backed mechanically by `tests/integration/test_no_ci_training_guard.py`,
which starts enforcing the moment a workflow file appears — the same posture as
3a.9's guard, which sat skipped until 4a added an `api` service.

### 5.3 — OPEN CONFLICT the maintainer must resolve before 5.4 (weld model)

The Kaggle Welding Defect corpus has THREE classes (Bad Weld / Good Weld /
Defect). The deployed Roboflow model emits SEVEN, and the `welding-inspection`
MODIFIED requirement "Weld Defect Inspection" still says "retrained,
Roboflow-based" and enumerates those seven plus the `Bad Welding -> Cordon
Irregular` report mapping. Design assigns Kaggle; no merge is permitted; both
cannot be true after 5.4. Options (a) retrain on Kaggle and amend the spec
delta, (b) keep Roboflow via `weld-roboflow-legacy.yaml` and amend the design,
(c) train both and decide with numbers — all three stay open, none is
foreclosed. Full write-up in `docs/metrics.md`, "Class Taxonomy Handling".

### 5.1-5.6 — deviations recorded during apply

1. **A `training/` package was added** rather than growing two root-level
   scripts. The VOC->YOLO converter was duplicated-by-fate between them (only
   `train_surface_model.py` had one); sharing it is what makes 5.3 the same
   mechanism as 5.2 instead of a parallel implementation.
2. **The legacy Roboflow weld run was preserved, not deleted**
   (`training/configs/weld-roboflow-legacy.yaml` + `train_welding_model()`), so
   the currently committed weights stay reproducible while the conflict above is
   open.
3. **`--dry-run`/`--require-pinned` added beyond the task text.** Task 5.1 asks
   for pinning; a flag that refuses to start an unpinned run is what makes the
   pin load-bearing instead of decorative, and it is the only part of a training
   script that can be tested for free.
4. **Slice size exceeded the ~150-250 LOC forecast** (~1050 authored lines:
   ~640 code/config/tests, ~410 docs). The docs are the deliverable for 5.1/5.6,
   and the test/config split is what keeps the taxonomy rule mechanical.
5. **`requirements-training.txt` added** (`kagglehub`, `scikit-learn`, pinned).
   Both were UNDECLARED imports of the pre-existing `train_surface_model.py`.
   They go in their own file, not `requirements.txt`, for the same reason
   `requirements-ui.txt` exists: the `api` image must not carry dataset clients,
   and training never runs in a container.

## Notes on Cross-Cutting Items

- pytest scaffold lands with 1a (task 1a.1) per cross-cutting guidance — 1b reuses it, no duplicate work.
- `--workers 1` config-guard test lands in 3a (task 3a.9), verified again structurally by 4a's compose file (task 4a.4).
- New platform deps pinned explicitly in 3a (task 3a.10), not left implicit.
- `opencv-contrib-python` conflict fix (Dockerfile uninstall step + `cv2.aruco` smoke-check) is a 3b task (3b.7) since it gates ONNX/Docker image build, though it is equally load-bearing for 1a/1b's ArUco calls at runtime — call out in PR description that 1a/1b unit tests run on host Python and are NOT protected by this Docker-level fix; CI/integration must run in the fixed container.
