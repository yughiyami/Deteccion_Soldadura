# Design: Pre-Weld Inspection Modules + FastAPI/ONNX Platform

## Technical Approach

Split the current Streamlit monolith (`app.py`) into a layered platform:

- `api/` FastAPI service = single source of inference and ficha logic.
- Streamlit becomes a thin HTTP client (no model loading, no CV, no DB).
- Two classical-CV packages (`modules/contaminant/`, `modules/vgroove/`) are pure,
  deterministic functions consumed by the API and unit-tested with synthetic fixtures.
- ONNX Runtime is the primary inference path; `.pt` retained as fallback.
- SQLite (WAL) persists patterns, fichas history, measurements, and recapture state.
- `docker-compose` runs `api` + `ui`. Retraining is an isolated final slice.

All acceptance logic maps to AWS D1.1 clauses declared in the delta specs.

## Target Architecture

```
                 multipart image + json
Streamlit UI  ─────────────────────────────▶  FastAPI (api/)
(thin client)                                    routers/  ── schemas/ (pydantic)
     ▲                                           services/ ─┬─ onnx_service (ORT sessions)
     │ verdicts, annotated-image URL, PDF        ├─ contaminant_service ─▶ modules/contaminant
     └──────────────────────────────────────────┤─ vgroove_service     ─▶ modules/vgroove
                                                 ├─ ficha_service (WeasyPrint)
                                                 └─ storage (SQLite WAL, single writer)
                                              annotated images ─▶ data/artifacts/<joint_id>/*.png
```

`api/` layout: `main.py`, `routers/{inference,contaminant,vgroove,patterns,fichas,recovery}.py`,
`services/*.py`, `schemas/*.py`, `storage/{db.py,migrations.py}`.

Annotated images are written to a shared `data/artifacts/` volume; the API returns
a relative URL the UI fetches — keeps JSON payloads small and PDFs able to embed
by path. `joint_id`/`pattern_id`/`measurement_id` used in paths (`data/artifacts/<joint_id>/*.png`)
and lookups (`GET /fichas/{joint_id}.pdf`) are server-generated UUIDs, format-validated
(regex) before any path construction, and never taken raw from clients — closing any
path-traversal vector.

## Architecture Decisions (ADR)

| Decision | Choice | Alternatives | Rationale |
|---|---|---|---|
| Endpoint style | **Sync `def` endpoints** | async | CV/ONNX are CPU-bound and blocking; FastAPI runs sync routes in a threadpool, avoiding event-loop starvation. No async I/O gain here. |
| Image transport | **multipart/form-data** | base64 JSON | ~33% smaller, native `UploadFile` streaming, standard for file upload. base64 bloats payload and memory. |
| Annotated-image location | **Shared `data/artifacts/` volume, URL returned** | embed base64 in JSON | Small responses; PDF embeds by filesystem path; UI fetches on demand. |
| ΔE formulation | **Scalar ΔE2000 vs pattern mean, thresholded against a capture-time-fixed σ of ΔE2000** | ΔE76 / per-channel Lab bands | ΔE76 is perceptually non-uniform in blue/near-neutral regions (oxide/oil hues), inflating false positives. ΔE2000 is the CIE-recommended perceptual metric; cost is negligible per-pixel with vectorized numpy. Because ΔE2000 is a SINGLE perceptual scalar (combining ΔL'/ΔC'/ΔH'), it must NOT be thresholded against three independent per-channel Lab bands — that is mathematically incoherent. Instead: `deviant = ΔE2000(pixel_lab, pattern_mean_lab) ≥ k·σ_ΔE`. `σ_ΔE` is computed ONCE, at golden-pattern capture/recalibration time, as the standard deviation of the ΔE2000 distances of the golden pattern's OWN captured pixels from their own computed `pattern_mean_lab` (i.e. the pattern's internal color variance expressed in ΔE2000 units). It is persisted with the pattern record alongside `pattern_mean_lab` and reused UNMODIFIED for every subsequent production inspection against that pattern — it is NEVER recomputed from a production capture (a production image contains no golden-pattern pixels). |
| Illumination normalization | **L-channel mean matching** (shift capture L so its non-specular mean equals pattern L mean) | CLAHE | CLAHE alters LOCAL contrast, corrupting the chromatic signal detection relies on. Global L-shift preserves a/b chroma relationships ONLY if illuminant chromaticity is constant between pattern and production captures; it does not correct a/b drift from color-temperature changes (see Assumptions & Limits). |
| Contaminant k (σ multiplier) | **k = 2.5 (default, configurable)** | 2.0 / 3.0 | 2.5×`σ_ΔE` (the capture-time-fixed standard deviation of the golden pattern's own internal ΔE2000 distribution, NOT per-channel Lab sigma and NOT recomputed from production captures) ≈ 98.8% one-sided coverage of clean-pattern variation; balances noise rejection against contaminant sensitivity. Fixed default, overridable per pattern. |
| Reference object (Module B) | **Printed ArUco marker of known side length (mm)** | coin / ruler / chessboard | ArUco is detected sub-pixel and robustly by `cv2.aruco` with pose+corners, gives unambiguous known geometry and orientation, trivial to place. Coins vary; rulers need segmentation. **Dependency note: `cv2.aruco` ships only in `opencv-contrib-python`, NOT base `opencv-python`; `requirements.txt` MUST pin `opencv-contrib-python` (using the wrong package raises `AttributeError: module 'cv2' has no attribute 'aruco'` at runtime). See the OpenCV package-conflict note below.** |
| Canny thresholds | **Otsu-derived auto (`t=Otsu; lo=0.5t, hi=t`) computed on a JOINT ROI, not the full frame** | fixed / full-frame Otsu | Auto adapts to per-capture lighting/contrast; fixed thresholds fail across cameras. But full-frame Otsu is unstable: background/fixtures/ArUco produce a non-bimodal histogram, and Otsu operates on intensity, not gradient magnitude, so it is only an approximation of an ideal edge threshold. Canny/Hough therefore run on an ROI cropped around the joint (see Module B pipeline). |
| PDF library | **WeasyPrint (HTML/CSS templates)** | ReportLab | Annotated-image reports with tables/thresholds are far simpler as HTML/CSS; matches web-report layout. Tradeoff: needs Pango/GTK — acceptable since we control the Linux `api` container (add `libpango`, `libcairo`, `libgdk-pixbuf`); UI container needs no PDF deps. |
| Parity tolerance | **Same detection set at IoU≥0.5, score Δ≤0.02, box-corner Δ≤2 px, on a fixed 30-image set** | exact bit match | FP16/graph-opt causes tiny float drift; exact match is unrealistic. These deltas are below reporting significance; a miss/extra box fails the test explicitly. |
| SQLite concurrency | **WAL mode + process-wide write serialization (a single `threading.Lock` around every write in the storage layer) + `busy_timeout`** | Postgres / file locks / naive "single process" | FastAPI runs sync endpoints in a THREADPOOL, so multiple threads in one process write concurrently — "single process" alone does NOT prevent `SQLITE_BUSY` or lost updates. A storage-layer `threading.Lock` serializes all writes; WAL allows concurrent reads; `busy_timeout` (e.g. 5000 ms) is defense-in-depth if any unguarded contention slips through. Counter updates use atomic SQL (see below), not read-then-write. **Hard constraint: the `api` service MUST run as a single worker process (uvicorn/gunicorn `--workers 1`, no process-level parallelism)** — the `threading.Lock` is process-scoped, so multiple worker processes would each hold their own lock and silently defeat write serialization, reintroducing the write race. This is a documented limitation of the SQLite-backed persistence layer; migrating to PostgreSQL is the documented upgrade path if multi-worker/horizontal scaling is ever required. This `--workers 1` constraint MUST be encoded in the `api` service's docker-compose command/entrypoint when that slice lands. No external DB needed for local/docker scope. |
| ONNX session concurrency | **One shared `ort.InferenceSession` per model, `intra_op_num_threads` capped** | new session per request / unbounded threads | A single `InferenceSession` is safe for concurrent `run()` calls, so it is shared across threadpool requests. ONNX Runtime's default intra-op threading uses all cores; under the FastAPI threadpool this over-subscribes CPUs and degrades tail latency. Cap `SessionOptions.intra_op_num_threads` (e.g. 2–4) relative to expected concurrent request volume. |
| Identifier handling | **Server-generated UUIDs, format-validated before path/DB use; parameterized queries** | client-supplied IDs / string interpolation | `joint_id`/`pattern_id`/`measurement_id` are UUIDs minted server-side and validated by regex/format check before ANY filesystem path construction (`data/artifacts/<joint_id>/*.png`) or DB lookup, preventing path traversal. All SQLite access uses `?` placeholders — never raw string/path interpolation. |
| Migrations | **`schema_version` table + ordered idempotent SQL steps** | Alembic | Zero-dependency, sufficient for a handful of tables. |

### Dependencies: OpenCV package conflict (transitive)

`cv2.aruco` (load-bearing for BOTH new CV modules' calibration/alignment) requires the
`contrib` build, but two existing transitive dependencies drag in conflicting OpenCV variants
that install into the SAME `cv2/` namespace: `ultralytics` requires `opencv-python>=4.6.0` and
`roboflow` pins `opencv-python-headless==4.10.0.84` (exact). pip's resolver does NOT treat
`opencv-python`, `opencv-python-headless`, and `opencv-contrib-python` as mutually exclusive —
they all provide the `cv2` package, so whichever installs LAST wins non-deterministically, and a
losing `contrib` install re-manifests the `AttributeError: module 'cv2' has no attribute 'aruco'`
runtime failure. This is a build-breaking risk that exists TODAY.

Resolution strategy — VERIFIED FINDING: a single `opencv-contrib-python==4.10.0.84` pin in
`requirements.txt` does NOT resolve this. A `pip install --dry-run` of the current
`requirements.txt` (ultralytics + roboflow + `opencv-contrib-python==4.10.0.84`) resolves to THREE
OpenCV distributions installed SIMULTANEOUSLY: `opencv-contrib-python-4.10.0.84` (our pin),
`opencv-python-5.0.0.93` (pulled transitively by `ultralytics`), and `opencv-python-headless-4.10.0.84`
(pulled transitively by `roboflow`). pip does not treat these same-`cv2`-module, different-PyPI-name
packages as conflicting, so all three land in site-packages and whichever's `cv2/` files are written
last wins non-deterministically. The Round-4 claim that "a single pin resolves it" is therefore FALSE
and has been retracted here.

What `constraints.txt` can and cannot do: pip constraints files can only pin the version of a
package that would be installed anyway; they CANNOT exclude a package. The committed
`constraints.txt` (repo root) pins `opencv-python==4.10.0.84` and `opencv-python-headless==4.10.0.84`
as a PARTIAL mitigation only — it prevents version DRIFT of the transitive wheels (so at least all
three variants share the same `4.10.0.84` `cv2` build family) but does NOT prevent them from being
installed. It is not, by itself, a deterministic fix.

The concrete, verified-workable fix (slice-1 requirement): after installing, explicitly remove the
bare and headless variants so only `opencv-contrib-python`'s `cv2` module remains resident. This is a
**Dockerfile / apply-phase step**, not something `requirements.txt` or `constraints.txt` alone can
achieve:

```dockerfile
RUN pip install -r requirements.txt && \
    pip uninstall -y opencv-python opencv-python-headless
```

(`pip install --no-deps -r requirements.txt` is rejected as too broad — it would break every other
transitive dependency, not just OpenCV. Pinning ultralytics/roboflow to versions with a uniform
OpenCV variant is a possible future alternative but its version research is out of scope for this
design.) This uninstall step is a **slice-1 implementation task** on the `api` service Dockerfile and
MUST be verified with an import + `cv2.aruco` smoke check when slice 1 lands. Do NOT rely on
`requirements.txt`/`constraints.txt` alone for deterministic OpenCV resolution — they cannot provide it.

#### Slice 3b empirical correction: the uninstall alone is ALSO insufficient

The two-line fix above was implemented verbatim in the Dockerfile in Slice 3b (task 3b.7) and the
`cv2.aruco` smoke check it mandates **failed the build**. Measured `docker build` output, 2026-08-02,
`python:3.11-slim`:

```
Successfully installed ... opencv-contrib-python-4.10.0.84 opencv-python-5.0.0.93
                          opencv-python-headless-4.10.0.84 ...
Found existing installation: opencv-python 5.0.0.93
  Successfully uninstalled opencv-python-5.0.0.93
Found existing installation: opencv-python-headless 4.10.0.84
  Successfully uninstalled opencv-python-headless-4.10.0.84
AttributeError: module 'cv2' has no attribute 'aruco'
```

Mechanism: all three distributions install into ONE `cv2/` directory, so the last writer's files
occupy paths that appear in the OTHER distributions' `RECORD` manifests. `pip uninstall
opencv-python` therefore deletes files that at that moment belong to `opencv-contrib-python`,
leaving a mutilated package that still imports and no longer has `aruco` — reproducing, via the
documented fix, exactly the runtime failure the fix exists to prevent.

Corrected, build-verified step (contrib is reinstalled last and is the final writer into `cv2/`; the
version is read out of `requirements.txt` so the pin keeps one source of truth):

```dockerfile
RUN pip install --no-cache-dir -r requirements.txt && \
    pip uninstall -y opencv-python opencv-python-headless && \
    grep '^opencv-contrib-python==' requirements.txt > /tmp/opencv-pin.txt && \
    pip install --no-cache-dir --force-reinstall --no-deps -r /tmp/opencv-pin.txt && \
    rm /tmp/opencv-pin.txt && \
    python -c "import cv2; cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)"
```

Enforced by `tests/integration/test_dockerfile_opencv_guard.py`. Note what earned this correction: the
smoke check. A build without it would have shipped a green image whose ArUco gates fail on the first
production capture.

## Module A Pipeline (`modules/contaminant/`)

**Golden Pattern capture-time validation (precondition, at pattern creation)**: because Module A's
alignment gate (step 1) requires an ArUco marker in BOTH the pattern reference image and every
production capture, the reference image itself MUST contain a valid ArUco marker. At Golden Pattern
capture time the system SHALL detect an ArUco marker in the reference image and SHALL REJECT the
capture with an explicit error ("no ArUco marker in reference image — pattern not stored") if none is
found — the pattern is NEVER stored. This is a pattern-creation error, DISTINCT from the production
NO MEDIBLE cause "reference marker not found in capture" (which blames the current production image),
and it is NOT a NO MEDIBLE outcome because no measurement is attempted.

1. **Pattern & alignment gate**: verify a golden pattern is selected, then spatially register the
   new capture to the pattern's reference region before any ΔE2000 comparison (ΔE2000 is highly
   sensitive to spatial misregistration). **Method: ArUco-based homography** — reuse an ArUco marker
   as a shared spatial anchor (consistent with Module B's calibration marker approach): detect the
   marker in both the stored golden-pattern reference image and the new capture, compute the
   homography mapping capture→pattern from the four marker corners, and warp the capture into the
   pattern's reference frame. "Aligned" means numerically: the marker is detected in the capture AND
   the homography re-projection error of the marker corners is below a configurable tolerance
   (default ≤ 2.0 px). Differentiated failures short-circuit to NO MEDIBLE (see decision tree):
   pattern not selected; reference marker not found in capture; alignment error exceeds tolerance.
2. `cv2.cvtColor(BGR, COLOR_BGR2Lab)` on capture and pattern region.
3. Specular mask: exclude pixels where `L` is saturated (`L ≥ 245`) AND local chroma
   `sqrt(a²+b²)` is low; excluded from all stats and area denominators. `valid_area` = ROI pixels
   remaining after specular exclusion.
4. **Minimum-valid-area gate**: if `valid_area < 0.50 · ROI_area` (specular/saturated area exceeds
   50% of the frame ROI), return NO MEDIBLE "insufficient valid area" instead of computing a
   percentage — this prevents division by a near-zero `valid_area` in the global rule.
5. Illumination normalize: shift capture L by `(mean_L_pattern − mean_L_capture)` over
   non-specular pixels (ADR). a/b are NOT normalized (see Assumptions & Limits: constant-illuminant
   requirement).
6. Reference statistic: `pattern_mean_lab` and `σ_ΔE` are NOT recomputed here. They are read from
   the persisted pattern record. Both were computed ONCE at golden-pattern capture/recalibration
   time: `σ_ΔE` is the standard deviation of the ΔE2000 distances of the golden pattern's OWN
   captured pixels from their own `pattern_mean_lab`. Threshold `T = k·σ_ΔE`, k=2.5, using this
   stored, unmodified `σ_ΔE`.
7. Per-pixel **ΔE2000** of the capture vs `pattern_mean_lab`; deviant pixel = `ΔE2000 ≥ T`
   (single scalar vs single scalar threshold — no per-channel bands).
8. Morphology on deviant mask: `MORPH_OPEN` (3×3) then `MORPH_CLOSE` (5×5) to drop speckle/fill holes.
9. Rule evaluation with attribution:
   - Global: deviant_area / valid_area ≥ 2.0% → RECHAZADO ("global area rule, AWS D1.1, threshold=2.0%").
   - Critical sub-zone near bevel: deviant / subzone_area ≥ 0.5% → RECHAZADO ("critical sub-zone rule, threshold=0.5%").
   - Both may fire; verdict lists ALL fired rules.
10. NO MEDIBLE decision tree (mirrors Module B rigor; NO MEDIBLE and RECHAZADO are never conflated):
    - no pattern selected → "pattern not selected"
    - ArUco reference marker not detected in the capture → "reference marker not found in capture"
    - homography re-projection error exceeds tolerance (default > 2.0 px) → "alignment error exceeds tolerance"
    - `valid_area < 0.50 · ROI_area` → "specular area exceeds threshold (insufficient valid area)"
    Module A NO MEDIBLE causes feed the SAME `recapture_attempts` state machine as Module B.

## Module B Pipeline (`modules/vgroove/`)

1. Blur gate first: variance of Laplacian; below threshold → NO MEDIBLE "image blurry".
2. Detect ArUco → corners → K (px/mm) from known side length.
3. Resolution gate: K < 5 px/mm → NO MEDIBLE "insufficient resolution" (no geometry attempted).
4. **ROI restriction**: crop to a region around the joint BEFORE edge detection, using a **required
   capture-time bounding box** (the operator draws it, or the UI provides a fixed capture guide/frame
   the joint must be placed within) as the SOLE ROI source — consistent with this design's pattern of
   relying on operator-provided reference features (ArUco markers) elsewhere. This keeps
   background/fixtures/ArUco out of the Otsu histogram (Otsu-on-intensity is only an approximation of
   an edge threshold; see ADR). A "coarse initial detection" auto-ROI is explicitly NOT a design
   option for this slice; it is deferred to future work.
5. On the joint ROI: Grayscale → Gaussian blur → Canny (Otsu-derived thresholds, computed on the
   ROI) → HoughLinesP (`minLineLength ≈ 0.15·H_roi`, `maxLineGap` moderate).
6. Cluster segments by **angular separation** between segment orientations — group segments whose
   orientation angles differ by more than a minimum threshold (e.g. >20°) into two clusters,
   AGNOSTIC to absolute slope sign and in-plane frame rotation; length-weighted line fit per
   cluster. This angular-separation, rotation-agnostic clustering is the SOLE mandatory method.
   (Rationale: slope-sign clustering assumes a fixed vertex-up/down orientation; a rotated in-plane
   joint can make both bevel edges share the same slope sign, causing false "bevel vertex not visible".
   No slope-sign or vertex-vertical-orientation fallback is permitted, since either would
   reintroduce exactly the rotation bug this method eliminates.)
7. Two clusters with sufficient angular separation required; extrapolate the two bevel-face lines
   to their intersection = approximate bevel vertex reference.
8. Included angle via `atan2` on the two fitted direction vectors.
9. **Root-face edge detection (distinct step)**: with the approximate vertex from step 7,
   run a second, NARROWER Hough/edge search restricted to a small band around the vertex — band
   half-width `±N` pixels, where `N = max(K · margin_mm, N_min_px)` (`margin_mm` configurable, e.g.
   1.5 mm, scaled to pixels via K; `N_min_px` a documented pixel floor, default 15 px, so that near
   the 5 px/mm resolution floor the band does not collapse to ~7 px and spuriously fail measurable
   joints). Within this band, search for the two near-vertical edges corresponding to the plate
   end-faces (root faces). To avoid picking up bevel-line pixels at shallow bevel angles (near 55°,
   where a wide band can overlap the step-6 bevel-face Hough lines), candidate root-face edges MUST
   be **near-vertical** (within a tolerance of true vertical, default ±15°) AND MUST NOT be
   collinear/continuous with either step-6 bevel cluster. If no valid root-face edges are found in the
   initial band, the search widens the band ONCE (×1.5) and retries — this single documented retry
   guards against band-center error from step-7 vertex extrapolation (Hough fit noise shifting the
   true root-face edges just outside the initial band) before declaring NO MEDIBLE
   "root-face edges not found". This is the committed method — there is no "fixed vertical offset
   from the plate edge" alternative.
10. **Root gap**: root gap is NOT measured at the bevel lines' mathematical intersection (which
    converges to a single zero-gap point). It is the horizontal pixel distance between the two
    root-face edges from step 9, measured at the band's reference line — defined as the horizontal
    scanline at the vertical midpoint of the step-9 search band — giving the nonzero physical
    separation between the two plate end-faces per AWS D1.1. Convert the pixel gap to mm with K.
11. NO MEDIBLE decision tree:
    - blurry → "image blurry"
    - no ArUco → "reference object not found"
    - K<5 → "insufficient resolution"
    - <2 angularly-separated clusters OR no convergence in frame → "bevel vertex not visible"
    - narrow root-band search fails to find two near-vertical edges → "root-face edges not found"
12. If measurable: angle∉[55,65] OR gap∉[2.0,3.0] → RECHAZADO (rule named); else APROBADO.
    NO MEDIBLE and RECHAZADO are never conflated.

## Interfaces / Contracts

```python
# modules return dataclasses (pure, no I/O)
ContaminantResult(verdict, cause: str|None, fired_rules: list[str], global_area_pct, critical_area_pct)
VGrooveResult(verdict, cause: str|None, angle_deg, root_gap_mm, K_px_mm)
```

API (multipart in, JSON out unless noted):
- `POST /inference/surface`, `POST /inference/weld` → classes+boxes (ONNX).
- `POST /contaminant?pattern_id=` → ContaminantResult + annotated URL.
- `POST /vgroove` → VGrooveResult + annotated URL.
- `POST /patterns`, `GET /patterns?material=&lote=`.
- `GET /fichas/{joint_id}.pdf` → application/pdf.
- Recovery: `POST /recovery/{measurement_id}/attempt`, `POST /recovery/{measurement_id}/manual`.

## measurement-recovery (state machine)

State in SQLite `recapture_attempts(measurement_id, attempts, last_cause, unlocked_manual, updated_at)`.
`attempt` re-runs the module; on NO MEDIBLE increments counter and stores cause. The increment MUST
be atomic — `UPDATE recapture_attempts SET attempts = attempts + 1, last_cause = ? WHERE measurement_id = ?`
(server-validated ID via `?` placeholder) — NOT a read-then-write, to avoid a lost-update race
under the FastAPI threadpool; it also runs under the storage-layer write lock (see ADR). At
`attempts==3` sets `unlocked_manual=1`. `manual` endpoint rejected (409) unless unlocked; on
success writes measurement with `provenance='manual'` and applies the same AWS D1.1 acceptance
rules. Both Module A and Module B NO MEDIBLE causes drive this single state machine.

## SQLite Schema

- `schema_version(version)`.
- `patterns(id, material, lote, capture_date, signature_json, recal_policy, recal_date)`.
  `signature_json` persists the capture-time-computed signature: `pattern_mean_lab`, per-channel
  mean+σ in CIELAB (kept for diagnostics/future use), and the scalar `σ_ΔE` (stdev of the golden
  pattern's own pixels' ΔE2000 distances from `pattern_mean_lab`, computed once at capture/
  recalibration and reused unmodified for every production inspection).
- `fichas(joint_id, created_at, pdf_path, payload_json)`.
- `measurements(id, joint_id, kind, provenance, value_json, verdict, fired_rules, cause, created_at)`.
  `cause` is nullable and holds the NO MEDIBLE diagnosis (the `cause` field of
  `ContaminantResult`/`VGrooveResult`) when the verdict is NO MEDIBLE; NULL otherwise — giving the
  diagnosis a persistence path and enabling fichas to show diagnostic history.
- `recapture_attempts(measurement_id, attempts, last_cause, unlocked_manual, updated_at)`.
WAL enabled at connect; `busy_timeout` set; ALL writes serialized via a process-wide
`threading.Lock` in the storage layer (the FastAPI threadpool runs sync endpoints on multiple
threads, so a lock — not merely "one process" — is what prevents `SQLITE_BUSY`/lost updates).
All IDs are server-generated UUIDs, format-validated before use, and every query uses `?`
parameterized placeholders — never string interpolation.

## ONNX

Export via `YOLO(pt).export(format='onnx', opset=12, dynamic=False, imgsz=640)`. `onnx_service`
holds one `ort.InferenceSession` per model (CPUExecutionProvider), reused across requests. A single
`InferenceSession` is thread-safe for concurrent `run()` calls, so it is shared safely across the
FastAPI threadpool. ONNX Runtime's default intra-op threading uses ALL cores; under the threadpool
this over-subscribes CPUs and degrades tail latency, so cap `SessionOptions.intra_op_num_threads`
(e.g. 2–4) tuned to expected concurrent request volume. Pre/postprocess mirror Ultralytics
(letterbox 640, /255, NCHW, NMS at same conf/iou). Fallback: `INFERENCE_BACKEND` env / per-model
flag selects `.pt` when parity fails.

## PDF Fichas

WeasyPrint renders a Jinja/HTML template `api/templates/ficha.html` with sections
Trazabilidad/Geometría/Defectología/Dimensionalidad, embedding annotated images, measured
values vs thresholds, fired-rule attribution, NO MEDIBLE cause / diagnosis (when applicable, for
audit trail), provenance badges, and AWS D1.1 clause refs.
`api` container adds Pango/Cairo/GDK libs.

## Retraining Slice

Extend existing `train_model.py` (weld) and `train_surface_model.py` (surface). Class-mapping
strategy: datasets have divergent taxonomies (NEU-DET, GC10-DET, Kaggle Welding Defect), so use
**per-model dataset assignment** (surface model = GC10-DET/NEU-DET surface classes; weld model =
Kaggle Welding Defect) rather than a forced merge that would collapse incompatible labels. Document
a before/after metrics table (mAP50, mAP50-95, P, R per class) in `docs/metrics.md` for publication.
Training runs outside CI; only weights, ONNX, and metrics are committed.

## Testing Strategy

| Layer | What | Approach |
|---|---|---|
| unit (`tests/unit`) | Module A/B pure functions | Synthetic fixtures: programmatically drawn V-groove with known angle/gap + rendered ArUco; patches with known contamination %. Assert verdicts and NO MEDIBLE causes. Because Otsu-on-intensity is only an approximation of an edge threshold, edge/Hough tests MUST also exercise realistic low-bimodality textures (noisy backgrounds, fixtures, in-plane rotation), not just clean synthetic line drawings. |
| integration (`tests/integration`) | API contracts | FastAPI `TestClient`, multipart uploads, temp SQLite. |
| parity (`tests/parity`) | ONNX vs `.pt` | Fixed 30-image set; assert IoU≥0.5, score Δ≤0.02, box Δ≤2px. |
| config guard (`tests/integration`) | `api` single-worker constraint | An integration test (or docker-compose-file assertion) MUST verify the `api` service's startup command includes `--workers 1` (or an equivalent single-process constraint), so the SQLite process-wide-lock invariant (see SQLite concurrency ADR) is enforced MECHANICALLY — a future worker-count bump for perceived performance fails this test rather than silently reintroducing the write race. |

**Execution environment**: WeasyPrint depends on native GTK/Pango/Cairo libs that are notoriously
hard to install on native Windows. ALL pytest execution — especially integration tests that touch
ficha/PDF generation via `TestClient` — MUST run inside the Linux `api` container
(`docker compose run api pytest ...`) or an equivalent Linux devcontainer, NOT on the bare Windows
host. Pure-function unit tests (Modules A/B) can run on any host, but the canonical, CI-equivalent
run is inside the Linux container.

## Delivery Slicing (ask-on-risk)

| Slice | Scope | Rough size |
|---|---|---|
| 1a | pytest scaffold + `modules/contaminant` (Module A) pure fns + unit tests + synthetic patch fixtures (known contamination %) | ~150–220 |
| 1b | `modules/vgroove` (Module B) pure fns + unit tests + synthetic groove/ArUco fixtures (known angle/gap) | ~180–250 |
| 2 | SQLite storage + migrations + measurement-recovery state machine | ~200–300 |
| 3a | FastAPI routers/schemas/services skeleton + storage wiring | ~200–280 |
| 3b | ONNX service (export, session management, pre/post-processing parity) + parity test harness | ~180–250 |
| 4 | Streamlit thin client + WeasyPrint PDF fichas + docker-compose api+ui | ~300–400 |
| 5 | Retraining scripts/config + weights/ONNX + metrics/docs | ~150–250 |

Slice 1 was split into 1a/1b and Slice 3 into 3a/3b because each original slice bundled two
independent deliverables that jointly exceeded the ~400-line budget; the split keeps every slice
within budget without chained PRs. Slice 4 remains near the ceiling — recommend a chained PR if the
PDF template grows.

## Assumptions & Limits (publication credibility)

- **Perpendicular camera** assumed; oblique views bias angle/gap (documented, not corrected).
- **Passive 2D metrology**, not laser triangulation; depth-dependent effects unmodeled.
- **Lighting requirements**: diffuse, low-specular illumination; per-lote golden pattern +
  illumination normalization mitigate drift but do not eliminate it.
- **Minimum resolution ≥5 px/mm** derived generically from ±0.5 mm tolerance.
- **Constant illuminant chromaticity**: golden-pattern capture and production captures MUST use
  consistent color-temperature lighting (same light source/fixture). Illumination normalization
  shifts only the L channel; the system does NOT perform white-balance or chromatic-adaptation
  correction, so a/b (chroma) drift from changing illuminant color temperature (e.g. LED vs
  fluorescent) is uncorrected. Future work: gray-card or reference-patch-based a/b correction.
- **ArUco marker coplanarity**: the ArUco reference marker MUST be placed in the same plane as the
  joint/bevel being measured, as close as practically possible to the measurement ROI, so the
  derived px/mm calibration K is valid at the measurement location. Under the perpendicular-camera
  (non-orthographic) assumption, optical scale varies with distance-to-camera, so a non-coplanar or
  distant marker yields an invalid K.

## Migration / Rollout

Feature branch; monolith stays on `main` until `api`+`ui` stack passes parity + integration.
Revert = redeploy previous compose. `.pt` retained for ONNX fallback.

## Open Questions

- [ ] Critical sub-zone geometry near the bevel: operator-drawn ROI vs derived from Module B bevel vertex?
- [ ] Confirm no auth is acceptable for any non-local deployment.
