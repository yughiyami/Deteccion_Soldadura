# Runbook: retraining the two YOLO models (Slice 5, tasks 5.4 / 5.5 / 5.7)

**This is documentation. Running it downloads several GB and occupies a GPU for
hours.** Slice 5's script work (5.1, 5.2, 5.3, 5.6) is done; the three tasks
below are deliberately NOT executed automatically. The design puts training
outside CI precisely because it is a supervised, resource-heavy action whose
output — new weights — is committed and reviewed.

Read [`docs/metrics.md`](../docs/metrics.md) first. In particular the weld
model's **taxonomy conflict** (3-class Kaggle corpus vs the 7 classes the spec
scenario enumerates) is an open decision; do not start step 4 for the weld model
until it is settled.

---

## 0. Prerequisites

```bash
# A machine with a CUDA GPU. CPU training of YOLOv8n at 640px for 50 epochs on
# these corpora is measured in days, not hours.
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"

pip install -r requirements.txt -r requirements-training.txt   # + kagglehub, scikit-learn
export KAGGLE_USERNAME=... KAGGLE_KEY=...          # kagglehub credentials
export ROBOFLOW_API_KEY=...                        # only for the legacy weld config
```

Work on a branch. `git status` must be clean before step 4 so the diff after it
is exactly "new weights + new metrics".

---

## 1. Check the plan before spending anything (free, seconds)

```bash
python train_surface_model.py --dry-run
python train_model.py --dry-run
```

Each prints the resolved config, the stage order, both dataset taxonomies, the
weights/ONNX targets, and an `UNPINNED` warning for every dataset whose exact
version is not yet recorded. Nothing is downloaded and nothing is trained.

Useful variants:

```bash
python train_surface_model.py --dry-run --stages finetune     # legacy: GC10-DET only
python train_model.py --dry-run --dataset-config training/configs/weld-roboflow-legacy.yaml
python train_surface_model.py --dry-run --epochs 1            # what a smoke run would do
```

---

## 2. Download the datasets and PIN them (task 5.1's remaining half)

The scripts download on their own during step 4, but pinning needs the resolved
paths first, so do it explicitly:

```python
import kagglehub
for slug in (
    "zhangyunsheng/defects-class-and-location",          # GC10-DET
    "kaustubhdikshit/neu-surface-defect-database",        # NEU-DET   (confirm slug)
    "sukmaadhiwijaya/welding-defect-object-detection",    # Kaggle weld (confirm slug)
):
    print(slug, "->", kagglehub.dataset_download(slug))
```

If a slug 404s, find the current one on Kaggle, **update
`training/configs/*.yaml`**, and note the correction in `docs/metrics.md`.

Record for each dataset, in the provenance table of `docs/metrics.md`:

- the resolved cache path (it ends in `/versions/<N>` — that `<N>` is the pin),
- file count and total bytes:
  ```bash
  find "<path>" -type f | wc -l && du -sb "<path>"
  ```
- the split hash, after step 3 has written the YOLO tree:
  ```bash
  for split in train val; do
    printf '%s ' "$split"
    ls datasets/gc10_det_yolo/images/$split | sort | sha256sum
  done
  ```

Then mirror the versions into the `version:`/`split:` fields of
`training/configs/*.yaml` and confirm the plan is now reproducible:

```bash
python train_surface_model.py --dry-run --require-pinned    # must exit 0
python train_model.py --dry-run --require-pinned            # must exit 0
```

---

## 3. Measure the "before" numbers (task 5.5, first half)

`docs/entrenamiento_modelos.md` only kept global P/R/mAP50 — no per-class rows
and no mAP50-95 — so re-measure the CURRENT committed weights against the SAME
validation split the retrain will use, or the comparison is not like-for-like:

```bash
yolo val model=models/surface_model.pt data=datasets/gc10_det_yolo/data.yaml imgsz=640
yolo val model=models/welding_model.pt data=<weld data.yaml> imgsz=640
```

Copy the per-class table into the "Before" columns of `docs/metrics.md`.
(The weld "before" is a 7-class model; if the retrain is 3-class, say so in the
table rather than pretending the rows line up.)

---

## 4. Train (task 5.4) — the expensive step

```bash
# Surface: NEU-DET pretrain (30 epochs) then GC10-DET finetune (50 epochs).
python train_surface_model.py --device 0 2>&1 | tee runs/surface_retrain.log

# Weld: only after the taxonomy decision in docs/metrics.md is settled.
python train_model.py --device 0 2>&1 | tee runs/weld_retrain.log
```

Each script, on success, copies the finetune stage's `best.pt` over the path the
API serves (`models/surface_model.pt` / `models/welding_model.pt`) and prints the
two follow-up commands. Add `--no-publish` to inspect the result first and copy
by hand.

Plots and the results CSV land in `runs/detect/<run_name>_finetune/`. Keep the
confusion matrix / F1 / results PNGs — `docs/entrenamiento_modelos.md` links
that family of images.

---

## 5. Re-export ONNX (task 5.4, second half)

```bash
python scripts/export_onnx.py --force
```

`--force` matters: the exporter skips when the `.onnx` is newer than the `.pt`,
and after a `shutil.copy` the mtimes can be ambiguous. Both files must be
committed — `models/*.onnx` is un-ignored on purpose (Slice 3b deviation 7),
because ONNX is the primary serving path.

---

## 6. Re-run parity against the new weights (task 5.7)

```bash
docker compose build api
docker compose run --rm api pytest tests/parity -s
```

Canonical run is inside the Linux `api` container (design, execution-environment
note). Slice 3b's baseline against the pre-retraining weights was: surface worst
IoU 0.999988 / score Δ 2.2e-06 / corner Δ 1.5e-03 px; weld worst IoU 0.999984 /
score Δ 1.9e-06 / corner Δ 4.9e-04 px, zero unmatched detections.

A failure here is a model/export problem, not a tolerance problem — the ADR's
tolerances (IoU ≥ 0.5, score Δ ≤ 0.02, corner Δ ≤ 2 px) sit four orders of
magnitude above the measured noise. Do NOT widen them. `tests/parity/images.py`
crops the committed batch mosaics, so the set needs no new data; if
`test_the_parity_set_is_not_vacuous` fails, the retrained model stopped detecting
anything on its own training distribution, which is the finding.

---

## 7. Full suite + documentation (task 5.5, second half)

```bash
docker compose run --rm api pytest tests/unit tests/integration tests/parity
```

Then fill in, in `docs/metrics.md`:

- the provenance table (step 2),
- the before/after metrics tables and the per-class rows (steps 3 and 4),
- the run-environment table (date, GPU, ultralytics version, exact command,
  wall-clock, run directory, parity result).

Update `docs/entrenamiento_modelos.md`'s global figures and plots to match, and
tick 5.4/5.5/5.7 in `openspec/changes/pre-weld-modules/tasks.md`.

---

## 8. Commit

```bash
git add models/*.pt models/*.onnx docs/metrics.md docs/entrenamiento_modelos.md \
        docs/images training/configs
git commit -m "feat: retrain surface and weld models on pinned datasets"
```

Weights are large binaries: check `git count-objects -vH` before pushing, and
say in the PR description which corpus and which dataset version produced them.

---

## Rollback

The previous weights are the previous commit. `git checkout HEAD~1 -- models/`
restores both the `.pt` and the `.onnx` in one step, and the parity suite
re-validates them. Nothing else in the platform is touched by a retrain: the
class names the API reports come from the model's own metadata, and no code
path hard-codes them.
