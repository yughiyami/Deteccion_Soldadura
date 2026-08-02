"""Server-side identifier minting and strict format validation.

Design: ADR "Identifier handling".

`joint_id`, `pattern_id` and `measurement_id` are UUID4 values minted SERVER
side. A client never supplies one. Before ANY value reaches a filesystem path
(`data/artifacts/<joint_id>/*.png`) or a SQL statement, :func:`validate_id`
enforces the canonical lower-case UUID form, which closes the path-traversal
vector (`../../etc/passwd` and friends can never be a valid identifier).

Validation is deliberately strict: only the canonical 8-4-4-4-12 lower-case
hexadecimal form produced by :func:`new_id` is accepted. Uppercase, braced or
urn-prefixed variants are refused so that one identifier has exactly one
representation on disk and in the database.
"""

from __future__ import annotations

import re
import uuid

#: Canonical lower-case UUID, anchored. `fullmatch` is used anyway.
UUID_PATTERN = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)


class InvalidIdentifierError(ValueError):
    """Raised when a value is not a canonical server-minted identifier."""


def new_id() -> str:
    """Mint a new server-side identifier."""
    return str(uuid.uuid4())


def validate_id(value: object, kind: str = "identifier") -> str:
    """Return ``value`` if it is a canonical UUID, else raise.

    The rejected value is NEVER echoed in the message: it is untrusted input and
    must not be reflected into logs or HTTP responses.
    """
    if not isinstance(value, str) or not UUID_PATTERN.fullmatch(value):
        raise InvalidIdentifierError(
            f"invalid {kind}: expected a canonical lower-case UUID"
        )
    return value


__all__ = ["UUID_PATTERN", "InvalidIdentifierError", "new_id", "validate_id"]
