"""Colour annotation of stain-like surface detections.

Runs after ``predict`` on the surface route only. The YOLO fields (class,
confidence, bbox) and the detection count are never altered: the colour filter
annotates through ``Detection.color_analysis`` and never overrides the model.
A failure of the filter for one detection leaves that detection un-annotated
instead of failing the request.
"""

from __future__ import annotations

import logging
from typing import List, Sequence

import numpy as np

from api.schemas.inference import (
    AGREEMENT_CONSISTENT,
    AGREEMENT_CONTRADICTED,
    AGREEMENT_RECLASSIFIED,
    AGREEMENT_UNVERIFIED,
    ColorAnalysis,
    ColorMetrics,
    Detection,
)
from modules.stain_color import Verdict, analyze, image_color_spread

logger = logging.getLogger(__name__)

#: Surface classes whose colour can say something about rust vs oil. ``Inclusion``
#: is deliberately absent: inclusions are dark by nature, so a dark verdict would
#: "reclassify" every one of them as oil.
STAIN_CLASSES = frozenset({"Water_spot", "Oil_spot", "Silk_spot"})
_OIL_CLASS = "Oil_spot"


def agreement_for(class_name: str, verdict: str) -> str:
    if verdict == Verdict.NO_CONCLUYENTE:
        return AGREEMENT_UNVERIFIED
    if class_name == _OIL_CLASS:
        # Colour cannot confirm oil (black magnetite is as dark and neutral), only
        # fail to contradict it.
        return AGREEMENT_CONSISTENT if verdict == Verdict.ACEITE else AGREEMENT_CONTRADICTED
    return AGREEMENT_RECLASSIFIED


def annotate(image_bgr: np.ndarray, detections: Sequence[Detection]) -> List[Detection]:
    """Return the same detections, stain-like ones carrying ``color_analysis``."""
    annotated: List[Detection] = []
    # Image-wide statistics are computed once per request, never per detection.
    image_spread = None
    if any(d.class_name in STAIN_CLASSES for d in detections):
        try:
            image_spread = image_color_spread(image_bgr)
        except Exception:  # information only: analyze recomputes it when absent
            logger.exception("image colour statistic failed")
    for index, detection in enumerate(detections):
        if detection.class_name not in STAIN_CLASSES:
            annotated.append(detection)
            continue
        others = [d.bbox for i, d in enumerate(detections) if i != index]
        try:
            result = analyze(
                image_bgr, detection.bbox, exclude_boxes=others, image_spread=image_spread
            )
        except Exception:  # the colour filter must never drop a detection
            logger.exception("stain colour analysis failed for %s", detection.class_name)
            annotated.append(detection)
            continue
        analysis = ColorAnalysis(
            verdict=result.verdict,
            cause=result.cause,
            caveat=result.caveat,
            pattern=result.pattern,
            agreement=agreement_for(detection.class_name, result.verdict),
            metrics=ColorMetrics(**result.to_dict()["metrics"]),
        )
        annotated.append(detection.model_copy(update={"color_analysis": analysis}))
    return annotated


__all__ = ["STAIN_CLASSES", "agreement_for", "annotate"]
