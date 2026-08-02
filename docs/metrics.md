# Model Retraining: Provenance, Taxonomy and Metrics

Slice 5 of the `pre-weld-modules` change. Spec: `welding-inspection` —
"Mandatory Model Retraining".

This document is the reproducibility record for the two YOLO models. It is
written BEFORE the training runs on purpose: tasks 5.1/5.2/5.3/5.6 fix the
dataset assignment, the taxonomy rules and the CI invariant, and tasks
5.4/5.5/5.7 fill in what an actual run measured.

> **Status**: dataset assignment decided and encoded; **no retraining run has
> happened yet**. Every field below marked `TO BE FILLED IN AT TRAINING TIME` is
> unknown and MUST NOT be guessed — a fabricated hash or metric is worse than a
> blank one, because it looks auditable. The runbook is
> [`scripts/run_retraining.md`](../scripts/run_retraining.md).

---

## Dataset Provenance

### Per-model assignment (the decision)

Design `Retraining Slice`:

> Class-mapping strategy: datasets have divergent taxonomies (NEU-DET, GC10-DET,
> Kaggle Welding Defect), so use **per-model dataset assignment** (surface model
> = GC10-DET/NEU-DET surface classes; weld model = Kaggle Welding Defect) rather
> than a forced merge that would collapse incompatible labels.

| Model | Weights served | Datasets | Role |
|---|---|---|---|
| surface | `models/surface_model.pt` → `models/surface_model.onnx` | **GC10-DET** | finetune — defines the served 10-class taxonomy |
| surface | | **NEU-DET** | pretrain / augmentation only — labels discarded |
| weld | `models/welding_model.pt` → `models/welding_model.onnx` | **Kaggle Welding Defect Object Detection** | finetune — defines the served 3-class taxonomy |
| weld (legacy) | current committed weights | Roboflow `piticha/welding-owyo4` v2 | superseded; kept reproducible in `training/configs/weld-roboflow-legacy.yaml` |

The assignment is not prose only — it is encoded in
`training/configs/{surface,weld,weld-roboflow-legacy}.yaml` and enforced by
`training/dataset_config.py`. Weight paths come from
`api/services/model_catalog.py`, the single source of truth that
`scripts/export_onnx.py` and the API runtime also read.

### Version pinning

**TO BE FILLED IN AT TRAINING TIME (task 5.1).** Nothing here is filled in
because no dataset has been downloaded in this repository yet. At training time,
record what actually resolved — then mirror the same string into the `version:`
and `split:` fields of the matching entry in `training/configs/*.yaml`, and
re-run the plan with `--require-pinned` so an unpinned run cannot start.

| Dataset | Source identifier | Resolved version / commit | Files (count, bytes) | Split | Split hash |
|---|---|---|---|---|---|
| GC10-DET | `kaggle:zhangyunsheng/defects-class-and-location` | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| NEU-DET | `kaggle:kaustubhdikshit/neu-surface-defect-database` (slug to be confirmed) | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| Kaggle Welding Defect | `kaggle:sukmaadhiwijaya/welding-defect-object-detection` (slug to be confirmed) | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| Roboflow (legacy weld) | `roboflow:piticha/welding-owyo4/2` | workspace `piticha`, project `welding-owyo4`, **version 2** | _TBD_ | export's own train/valid/test | _TBD_ |

What "resolved version" means per source:

- **kagglehub**: the local cache path `kagglehub.dataset_download()` returns ends
  in the dataset version, e.g. `.../defects-class-and-location/versions/3`.
  Record that integer AND the path.
- **Roboflow**: workspace / project / version triple (already known: v2).
- **Split hash**: the VOC converter splits with
  `train_test_split(..., test_size=0.2, random_state=42)`. The seed alone does
  not pin the split, because the input is `glob()` order — so record a
  `sha256` over the sorted list of file stems per split. `scripts/run_retraining.md`
  gives the one-liner.

### Deliberately NOT recorded here

Raw datasets are not committed. Only weights, ONNX exports and the numbers in
this document enter the repository (spec: "only resulting weights and documented
before/after metrics SHALL be committed").

---

## Class Taxonomy Handling

### Surface: NEU-DET is PRETRAINING/AUGMENTATION ONLY — not merged

| | GC10-DET (10) | NEU-DET (6) |
|---|---|---|
| classes | Punching, Weld_line, Crescent_gap, Water_spot, Oil_spot, Silk_spot, Inclusion, Rolled_pit, Crease, Waist_folding | crazing, inclusion, patches, pitted_surface, rolled-in_scale, scratches |
| material | cold-rolled steel sheet | hot-rolled steel strip |

**Decision: GC10-DET alone defines the served taxonomy. NEU-DET runs as a
`pretrain` stage whose detection head is discarded before the GC10-DET
fine-tune.** Rationale:

1. The two label sets are not nested. Only `inclusion`/`Inclusion` is even
   nominally shared, and the remaining five NEU-DET classes (crazing, patches,
   pitted_surface, rolled-in_scale, scratches) have no GC10-DET counterpart. Any
   single-taxonomy training run therefore needs a mapping that either drops
   labels or forces distinct defect types into one class — precisely the
   "forced merge that would collapse incompatible labels" the design rejects.
2. Concatenating both taxonomies into a 16-class head is the other non-lossy
   option, and it is rejected for a DIFFERENT reason: the `welding-inspection`
   spec scenario "Operator uploads a base-material image" enumerates the ten
   GC10-DET names as what the system SHALL report. Widening the served class
   list is a spec change, not a training detail.
3. Pretraining keeps NEU-DET's value where it actually is — steel-surface
   texture and defect-shaped gradients in the backbone — while the head that
   produces production labels only ever sees GC10-DET. This satisfies the spec's
   "SHALL retrain ... using NEU-DET, GC10-DET" without any label mapping
   existing anywhere in the codebase.

That last point is mechanical, not aspirational:
`training/dataset_config.py` has **no field** for cross-dataset class remapping,
rejects a config that declares one (`class_map`, `merge_into`, ...), and requires
the single `finetune` stage's dataset to declare *exactly* the
`serving_taxonomy`. `tests/unit/test_training_dataset_config.py` asserts it.

### Weld: the Kaggle corpus NARROWS the served taxonomy — open spec conflict

| | Roboflow (deployed today, 7) | Kaggle Welding Defect (3) |
|---|---|---|
| classes | Bad Welding, Crack, Excess Reinforcement, Good Welding, Porosity, Spatters, Undercut | Bad Weld, Good Weld, Defect |

The design assigns the Kaggle corpus to the weld model, and no merge is
permitted, so retraining on it means the weld endpoint stops reporting Crack,
Porosity, Spatters, Undercut and Excess Reinforcement as distinct classes and
starts reporting a single `Defect`.

**This contradicts the `welding-inspection` spec's MODIFIED requirement "Weld
Defect Inspection"**, which still says "retrained, Roboflow-based" and whose
scenario enumerates the seven names plus the `Bad Welding → Cordón Irregular`
report mapping. Both cannot be true after task 5.4.

Unresolved — this is a decision for the maintainer, not for the training script:

- **(a)** Retrain on Kaggle as the design says, and amend the spec delta's weld
  scenario + `fichas_config.py`/report mapping to the 3-class vocabulary.
- **(b)** Keep the 7-class Roboflow corpus for the weld model
  (`--dataset-config training/configs/weld-roboflow-legacy.yaml`) and amend the
  DESIGN instead.
- **(c)** Train both and compare (the configs make this one flag), then decide
  with numbers.

Nothing in Slice 5's script work forecloses any of the three. The class names
the API reports are read from the model's own metadata
(`api/services/onnx_service.py`), so no code change is needed to serve either
taxonomy — but the spec text, and any downstream report mapping, is not
automatic.

---

## Before / After Metrics

**TO BE FILLED IN AT TRAINING TIME (task 5.5).** Spec scenario "Retraining
completed" requires a documented before/after comparison to land with the new
weights.

"Before" for the surface model is the run already documented in
[`entrenamiento_modelos.md`](entrenamiento_modelos.md) (P 0.715 / R 0.604 /
mAP@50 0.639 global); the weld model's is (P 0.694 / R 0.620 / mAP@50 0.665).
Those are global figures only — no per-class table was kept, and no mAP50-95 was
recorded, so the "before" per-class rows must be re-measured with
`yolo val` against the *current committed weights* on the *new* validation split
before the retrain, or the comparison is not like-for-like. The runbook has the
command.

### Surface model (`models/surface_model.pt`)

| Metric | Before | After | Δ |
|---|---|---|---|
| mAP50 | _TBD_ | _TBD_ | _TBD_ |
| mAP50-95 | _TBD_ | _TBD_ | _TBD_ |
| Precision | _TBD_ | _TBD_ | _TBD_ |
| Recall | _TBD_ | _TBD_ | _TBD_ |

Per class (Punching, Weld_line, Crescent_gap, Water_spot, Oil_spot, Silk_spot,
Inclusion, Rolled_pit, Crease, Waist_folding): _TBD_.

### Weld model (`models/welding_model.pt`)

| Metric | Before | After | Δ |
|---|---|---|---|
| mAP50 | _TBD_ | _TBD_ | _TBD_ |
| mAP50-95 | _TBD_ | _TBD_ | _TBD_ |
| Precision | _TBD_ | _TBD_ | _TBD_ |
| Recall | _TBD_ | _TBD_ | _TBD_ |

Per class: _TBD_ (which class list applies depends on the taxonomy decision
above — state which corpus produced the row).

### Run environment (fill in per run)

| Field | Surface | Weld |
|---|---|---|
| Date | _TBD_ | _TBD_ |
| Machine / GPU | _TBD_ | _TBD_ |
| Ultralytics version | _TBD_ | _TBD_ |
| Command | _TBD_ | _TBD_ |
| Wall-clock | _TBD_ | _TBD_ |
| Run directory | _TBD_ | _TBD_ |
| ONNX parity re-run (task 5.7) | _TBD_ | _TBD_ |

---

## CI and Training

Spec `welding-inspection`, scenario **"CI does not run training"**: *WHEN the CI
pipeline executes THEN it SHALL NOT perform model training, only tests against
committed artifacts.*

**Verified for task 5.6: there is no CI pipeline in this repository.** No
`.github/workflows/`, no `.gitlab-ci.yml`, no `.circleci/`, no
`azure-pipelines.yml`, no `Jenkinsfile`. The invariant is therefore trivially
satisfied today — nothing executes, so nothing trains.

That is a weak guarantee, so it is backed by a mechanical one:
`tests/integration/test_no_ci_training_guard.py` scans every one of those paths
and fails if a CI definition ever mentions a training invocation. It follows the
precedent set by the `--workers 1` (3a), OpenCV (3b), thin-client (4a) and
WeasyPrint (4b) config guards.

### What a future CI config MUST NOT contain

- `python train_surface_model.py` / `python train_model.py` in any form
  (including `--epochs 1` "smoke" runs — a training call is a training call).
- `yolo train` / `yolo detect train`, or any `.train(` call.
- `kagglehub.dataset_download(...)` or `Roboflow(...)` — CI must not pull
  datasets. Datasets are not committed and are not CI inputs.
- Any step that WRITES `models/*.pt` or `models/*.onnx`. Weights and exports are
  committed artifacts produced by a supervised run, reviewed in a PR.
- Secrets for dataset providers (`KAGGLE_KEY`, `ROBOFLOW_API_KEY`). If CI has no
  reason to download, it has no reason to hold the credentials.

### What a future CI config SHOULD contain

`pytest tests/unit tests/integration tests/parity`, run **inside the Linux `api`
image** (`docker compose run --rm api pytest ...`) — per the design's
execution-environment note, that is the canonical run: WeasyPrint's native stack
and the OpenCV/`cv2.aruco` fix only exist there. The parity suite validates the
COMMITTED ONNX exports against the COMMITTED `.pt` weights; it needs no dataset
and no GPU.
