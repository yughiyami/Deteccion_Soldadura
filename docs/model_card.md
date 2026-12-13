# Model card: surface and weld YOLO models

Evaluated 2026-12-12 with `scripts/evaluate_models.py` (in-process ONNX Runtime through the same inference service the API uses). Every number below was produced by that script on the splits named in the tables; re-run the commands in "Reproducing these numbers" to regenerate them.

These two models are a **screening aid for a human inspector**. They are not an acceptance authority and no capability claim (probability of detection) is made for them. See "Out of scope" and "Known weaknesses" before relying on any output.

## Models

| | Surface model | Weld model |
|---|---|---|
| File | `models/surface_model.onnx` (from `surface_model.pt`) | `models/welding_model.onnx` (from `welding_model.pt`) |
| SHA-256 of the served file | `04f29941b26274c59ced32389312493c49ff46cea7bdf91da3a1700613c5fadd` | `10d532fa88e8ef9c0f559c0f5de32aeb242795128a4851e749db6ea88c334706` |
| Architecture / training | YOLOv8n, 50 epochs, 640x640 (docs/entrenamiento_modelos.md) | YOLOv8n, 50 epochs, 640x640 (docs/entrenamiento_modelos.md) |
| Training data | GC10-DET (10 classes) | Roboflow `piticha/welding-owyo4` v2 (6 classes) |
| Classes | Punching, Weld_line, Crescent_gap, Water_spot, Oil_spot, Silk_spot, Inclusion, Rolled_pit, Crease, Waist_folding | Bad Welding, Crack, Excess Reinforcement, Good Welding, Porosity, Spatters |
| Served with | ONNX Runtime, confidence >= 0.25, NMS IoU 0.7 | ONNX Runtime, confidence >= 0.25, NMS IoU 0.7 |

The SHA-256 and the thresholds are printed in the "Procedencia de la inferencia" section of every ficha PDF generated from a session that ran the model, together with the SHA-256 of the inspected image. A ficha therefore points back to this card by file hash.

Training-time validation metrics recorded earlier in docs/entrenamiento_modelos.md (Ultralytics' own evaluation, which is not comparable with the table below): surface P 0.715 / R 0.604 / mAP50 0.639; weld P 0.694 / R 0.620 / mAP50 0.665.

## Intended use

- Pre-weld: highlight regions of a base-material photograph that deserve a closer look (surface indications), as input to the inspector's own judgement.
- Post-weld: highlight regions of a weld-bead photograph that may contain discontinuities (indications), as input to the inspector's own visual testing.
- Every output is an **indication**, not a defect. No acceptance criterion is evaluated on it. The verdict stays with the inspector, who must justify approving against the record.
- The class "Good Welding" only **localises** the bead ("Cordón localizado"). It is never evidence of acceptance: "no defect" can only come from the absence of defect detections and, in the end, from the inspector.

## Out of scope (do not use the models for this)

- Deciding acceptance or rejection of a weld on their own, or replacing direct visual testing under ISO 17637 when access allows (the ficha says so).
- Grading imperfections to ISO 5817 levels B/C/D. Those limits are mostly geometric formulas (height, width, thickness); a box has none of that.
- Measuring dimensions. There is no validated millimetre scale from the photo.
- Any capability statement ("detects flaws of size X with probability Y"). Probability of detection (POD) has **not** been established. See below.
- Rust or oil identification. The surface model has no rust class; the stain colour filter is an indicative, uncalibrated add-on (below).
- Images that are not visible-light photographs (radiography, ultrasound), other geometries (pipes, fillet welds in poor access), or lighting and cameras far from the training data. Not evaluated.

## Evaluation

Method: per class, a detection is a true positive when it has the same class name as a ground-truth box and IoU >= 0.5; each ground-truth box is claimed at most once, by the most confident detection. A detection of the wrong class counts as a false positive of its class and a miss of the true class. Precision = TP / (TP + FP); recall = TP / (TP + FN). Intervals are 95 % Wilson score intervals. Polygon labels (Roboflow segmentation export, more than 5 values per line) are reduced to the bounding box of their points. The operating point is the served one (confidence 0.25), so these are not mAP figures and not comparable with the training-time metrics above.

### Weld model on `welding-2/test` (139 images, 2882 polygon labels)

| Class | Support | TP | FP | FN | Precision [95 % CI] | Recall [95 % CI] |
|---|---|---|---|---|---|---|
| Bad Welding | 14 | 10 | 7 | 4 | 0.588 [0.360, 0.784] | 0.714 [0.454, 0.883] |
| Crack | 37 | 20 | 15 | 17 | 0.571 [0.409, 0.720] | 0.541 [0.384, 0.690] |
| Excess Reinforcement | 318 | 221 | 197 | 97 | 0.529 [0.481, 0.576] | 0.695 [0.642, 0.743] |
| Good Welding | 12 | 7 | 14 | 5 | 0.333 [0.172, 0.546] | 0.583 [0.320, 0.807] |
| Porosity | 624 | 430 | 336 | 194 | 0.561 [0.526, 0.596] | 0.689 [0.652, 0.724] |
| Spatters | 1877 | 1288 | 546 | 589 | 0.702 [0.681, 0.723] | 0.686 [0.665, 0.707] |
| **all classes (micro)** | 2882 | 1976 | 1115 | 906 | 0.639 [0.622, 0.656] | 0.686 [0.668, 0.702] |
| **defect classes only (micro)** | 2870 | 1969 | 1101 | 901 | 0.641 [0.624, 0.658] | 0.686 [0.669, 0.703] |

Macro average over classes with a defined value: precision 0.548, recall 0.651.

### Surface model on `gc10_yolo_dataset/images/val` (456 images, 748 box labels)

| Class | Support | TP | FP | FN | Precision [95 % CI] | Recall [95 % CI] |
|---|---|---|---|---|---|---|
| Crease | 17 | 6 | 8 | 11 | 0.429 [0.214, 0.674] | 0.353 [0.173, 0.587] |
| Crescent_gap | 51 | 51 | 13 | 0 | 0.797 [0.683, 0.877] | 1.000 [0.930, 1.000] |
| Inclusion | 86 | 27 | 54 | 59 | 0.333 [0.240, 0.441] | 0.314 [0.226, 0.418] |
| Oil_spot | 104 | 73 | 44 | 31 | 0.624 [0.534, 0.706] | 0.702 [0.608, 0.781] |
| Punching | 79 | 75 | 8 | 4 | 0.904 [0.821, 0.950] | 0.949 [0.877, 0.980] |
| Rolled_pit | 41 | 7 | 6 | 34 | 0.538 [0.291, 0.768] | 0.171 [0.085, 0.313] |
| Silk_spot | 186 | 111 | 86 | 75 | 0.563 [0.494, 0.631] | 0.597 [0.525, 0.665] |
| Water_spot | 69 | 47 | 12 | 22 | 0.797 [0.677, 0.880] | 0.681 [0.564, 0.779] |
| Weld_line | 115 | 111 | 31 | 4 | 0.782 [0.707, 0.842] | 0.965 [0.914, 0.986] |
| **all classes (micro)** | 748 | 508 | 262 | 240 | 0.660 [0.626, 0.692] | 0.679 [0.645, 0.712] |
| **defect classes only (micro)** | 748 | 508 | 262 | 240 | 0.660 [0.626, 0.692] | 0.679 [0.645, 0.712] |

Macro average over classes with a defined value: precision 0.641, recall 0.637.

Waist_folding has no instance in this validation split (and none in the training labels either, see below), so it has no row.

### Agreement with the earlier quick HTTP run

| | HTTP quick run | This script | Difference |
|---|---|---|---|
| Surface, P / R | 0.66 / 0.68 | 0.660 / 0.679 | none within rounding |
| Weld, P / R | about 0.60 / 0.69 | 0.639 / 0.686 | recall equal; precision 0.04 higher here |

The surface numbers coincide. The weld precision is about 0.04 higher than the quick run reported. I did not reproduce the quick run, so I cannot say why; the likely candidates are a different handling of the polygon labels (box from the polygon's bounding box here) or a different matching rule. Both runs agree that roughly a third of weld detections are false and roughly a third of labelled weld indications are missed.

## Known weaknesses

Read these as measurements on one split each, with the intervals above, not as properties of the technique.

**Weld model**
- Weak classes: Crack recall 0.541 [0.384, 0.690] (37 objects), Good Welding precision 0.333 and recall 0.583 (12 objects, wide intervals), Excess Reinforcement and Porosity precision 0.53 to 0.56. About a third of the weld detections are false and about a third of the labelled indications are missed.
- Class imbalance: Spatters are 1877 of 2882 labels (65 %), so the micro averages mostly describe spatter.
- **The test split is not independent of the training split.** 100 of the 139 test images carry a source file name that also exists in the training split (79 of 117 distinct source names). A pixel comparison of those 79 pairs found only 8 near-identical (mean absolute difference below 1 grey level; median difference 41), so most are not copies. Whether they are other crops, other frames or augmented variants of the same photograph was not determined. Either way, the weld numbers are probably optimistic for photographs of new parts. No training log in the repository proves which split was held out. A split by source photograph is needed before these figures mean anything about unseen welds.
- 640x640 "stretch" resize in the dataset export: aspect ratio is not preserved in the training images.

**Surface model**
- Weak classes: Rolled_pit recall 0.171 [0.085, 0.313], Inclusion precision 0.333 and recall 0.314, Crease recall 0.353, Silk_spot precision 0.563 and recall 0.597. Strong classes: Punching (recall 0.949), Weld_line (0.965) and Crescent_gap (1.000), the three with the most regular shapes.
- **Waist_folding is a class the model has but the data never taught**: it has no label in either the training or the validation split of this dataset copy (training labels contain class ids 0 to 8 only). Treat any Waist_folding output as unreliable.
- **GC10 images are greyscale** (all 60 sampled validation images have identical B, G, R channels) steel strips of 2048x1000 px, reduced to 640 px for the model. Phone photographs of a prepared joint are a different domain: colour, scale, background and defect size all differ. These numbers do not transfer to that domain.
- Because the images carry no colour, the model cannot have learned rust or oil from colour. Its "Oil_spot", "Water_spot" and "Silk_spot" are GC10 stain classes on rolled steel, not contaminant identification.
- Selection bias: the validation split is probably the one Ultralytics used to pick the best checkpoint, so the numbers are slightly optimistic. Not verified.

**Stain colour filter (`modules/stain_color`)**
- Annotates Water_spot, Oil_spot and Silk_spot detections with an indicative rust / oil / inconclusive verdict. It is **sin calibrar con fotos reales**: its thresholds were never validated against labelled photographs under real lighting, and the literature found no validated colour rule that separates oil from rust on steel (docs/investigacion_proyectos_similares.md, section 5). It can contradict the YOLO class but never changes it, and it can never confirm oil. The ficha prints it with that label.

**No probability of detection (POD)**
- Precision and recall on a dataset split are not POD. A POD claim needs physical coupons with flaws of known size imaged under controlled variation, at least 60 independent flaws for a hit/miss analysis (AFRL / ASNT reference, research report section 4.1 [V]), no testing on training data, and false calls reported next to POD. Until then, do not state what size of flaw the system detects.

## Data licences (as far as the dataset files say)

| Dataset | Used for | Licence found |
|---|---|---|
| Roboflow Universe `piticha/welding-owyo4` v2 (`welding-2/data.yaml`, `README.roboflow.txt`) | weld model; evaluation split above | **CC BY 4.0** ("Provided by a Roboflow user"). Attribution required. Version 2 export dated 2025-08-21, 1373 images, "no image augmentation", 640x640 stretch |
| GC10-DET (`GC10-DET-Metallic-Surface-Defect-Datasets/README.md`) | surface model; evaluation split above | **No licence is stated.** The README only says use is welcome and asks to cite the paper "Deep Metallic Surface Defect Detection: the New Benchmark and Detection Network". Treat the terms as undefined until confirmed with the authors; the Kaggle listing named in docs/metrics.md (`zhangyunsheng/defects-class-and-location`) was not checked |

Other Roboflow weld datasets exist under CC BY-NC-SA 4.0, which restricts commercial use (research report section 2.2); this one is CC BY 4.0, but re-check the licence of any dataset used for a retrained model.

## Reproducing these numbers

```
python scripts/evaluate_models.py --model weld --split <welding-2>/test
python scripts/evaluate_models.py --model surface --split <gc10_yolo_dataset>/images/val
```

Class names are read from the dataset's `data.yaml` and matched by name, not by id. Add `--json-out report.json` for the full report (counts, file hash, thresholds, label kinds). The pure parts (label parsing for box and polygon formats, IoU matching, Wilson intervals) are unit-tested in `tests/unit/test_evaluate_models.py`.

## Next steps (deliberately not implemented)

Ordered as in the research report (docs/investigacion_proyectos_similares.md, section 7). None of these is needed for the current behaviour and each would change what the system claims or does:

1. Re-split the weld data by source photograph and re-measure; evaluate on an external set (LoHi-WELD allows commercial use with citation).
2. ISO 5817 B/C/D grading from measured geometry (height, width, thickness, undercut depth, pore diameter entered with a gauge), instead of from a detection class.
3. Marker-based millimetre scale (ArUco / ChArUco) with an uncertainty statement.
4. Per-class operating thresholds and calibration (Platt / isotonic) with an explicit "indeterminate, inspector decides" band. Changes detection behaviour, so it needs its own held-out set.
5. Tiled inference (SAHI / Ultralytics `tile`) and higher export resolution for small defects.
6. A retraining loop with guard rails: log accept / edit / reject per detection, filter and drift-check before any retraining, a frozen golden test set, no automatic retraining.
7. UV-A (365 to 405 nm) oil detection recorded by the inspector, and a 20 to 50 image labelled set per class under controlled lighting to calibrate or replace the colour filter.
8. A POD protocol on physical coupons (60 or more independent flaws), with false calls.
9. Part / serial / weld-ID linkage and an API or webhook towards ERP / MES systems.
