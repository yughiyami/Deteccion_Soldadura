"""`POST /inference/surface`, `POST /inference/weld`.

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint".

The route signatures are FINAL as of Slice 3a. Slice 3b swaps the injected
`InferenceService` for the ONNX-backed one and touches nothing in this file.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from api.dependencies import get_inference_service
from api.schemas.inference import InferenceResponse
from api.services.images import decode_upload
from api.services.inference_service import (
    MODELS,
    InferenceService,
    UnknownModelError,
)

router = APIRouter(prefix="/inference", tags=["inference"])


def _run(model: str, file: UploadFile, service: InferenceService) -> InferenceResponse:
    if model not in MODELS:  # defensive: the paths below are already literal
        raise UnknownModelError(model)
    image = decode_upload(file)
    height, width = image.shape[:2]
    return InferenceResponse(
        model=model,
        backend=service.backend,
        image_width=width,
        image_height=height,
        detections=service.predict(model, image),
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
