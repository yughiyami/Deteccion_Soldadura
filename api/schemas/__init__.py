"""Pydantic request/response models for the inspection API.

Responses mirror the module dataclasses (`ContaminantResult`, `VGrooveResult`)
field-for-field and add only the server-generated identifiers, so the UI never
has to reconcile two vocabularies. Requests are multipart (see the ADR "Image
transport"), which is why most inputs are `Form`/`Query` parameters declared in
the routers rather than JSON bodies.
"""

from __future__ import annotations
