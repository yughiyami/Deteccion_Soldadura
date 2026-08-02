"""Service layer: the only place routers touch modules, storage or the disk.

Routers stay signature-thin (parse -> delegate -> serialize) so Slice 3b can
replace `inference_service` and Slice 4b can add `ficha_service` without
reopening the HTTP contract.
"""

from __future__ import annotations
