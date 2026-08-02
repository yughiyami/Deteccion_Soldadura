"""Service layer: the only place routers touch modules, storage or the disk.

Routers stay signature-thin (parse -> delegate -> serialize), which is what let
Slice 3b replace `inference_service` and Slice 4b add `ficha_service` without
reopening the HTTP contract: `GET /fichas/{joint_id}.pdf` kept the path, the
parameter and the 404 it was mounted with in Slice 3a, and only its body moved.
"""

from __future__ import annotations
