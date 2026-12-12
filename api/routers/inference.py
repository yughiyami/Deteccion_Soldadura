"""`POST /inference/surface`, `POST /inference/weld`.

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint".

The route signatures are FINAL as of Slice 3a; Slice 3b kept them byte-for-byte
and only swapped the injected `InferenceService` for the ONNX-backed router.

One line inside `_run` did change: the reported backend now goes through
`resolve_backend`, because `INFERENCE_BACKEND_SURFACE=pt` may put the two models
on different engines and the envelope must name the one that actually ran.
Services with only the Slice 3a flat `backend` attribute are unaffected.

Phase 2: surface detections of stain-like classes are annotated with a colour
verdict (`api.services.stain_service`); the weld route is unchanged.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from api.dependencies import get_inference_service
from api.schemas.inference import InferenceResponse
from api.services import provenance, stain_service
from api.services.images import decode_bytes, read_upload
from api.services.inference_service import (
    MODELS,
    SURFACE,
    InferenceService,
    UnknownModelError,
    resolve_backend,
)

router = APIRouter(prefix="/inference", tags=["inference"])


def _run(model: str, file: UploadFile, service: InferenceService) -> InferenceResponse:
    if model not in MODELS:  # defensive: the paths below are already literal
        raise UnknownModelError(model)
    payload = read_upload(file)
    image = decode_bytes(payload)
    height, width = image.shape[:2]
    detections = service.predict(model, image)
    if model == SURFACE:  # colour annotates stain-like classes; weld is untouched
        detections = stain_service.annotate(image, detections)
    backend = resolve_backend(service, model)
    return InferenceResponse(
        model=model,
        backend=backend,
        image_width=width,
        image_height=height,
        detections=detections,
        provenance=provenance.build(
            service, model, backend, payload, colour_filter=model == SURFACE
        ),
    )


@router.post("/surface", response_model=InferenceResponse)
def infer_surface(
    file: UploadFile = File(...),
    service: InferenceService = Depends(get_inference_service),
) -> InferenceResponse:
    """Surface-defect inference on an uploaded base-material image."""
    return _run("surface", file, service)


@router.post("/weld", response_model=InferenceResponse)
def infer_weld(
    file: UploadFile = File(...),
    service: InferenceService = Depends(get_inference_service),
) -> InferenceResponse:
    """Weld-defect inference on an uploaded post-weld image."""
    return _run("weld", file, service)


__all__ = ["router"]
