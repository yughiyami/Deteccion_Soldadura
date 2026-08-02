"""Server-side identifier minting and format validation.

Design: ADR "Identifier handling" — `joint_id`/`pattern_id`/`measurement_id` are
UUIDs minted SERVER-side and format-validated before ANY filesystem path
construction (`data/artifacts/<joint_id>/*.png`) or DB lookup. A client-supplied
identifier is never trusted, which closes the path-traversal vector.
"""

from __future__ import annotations

import uuid

import pytest

from api.storage.ids import InvalidIdentifierError, new_id, validate_id

pytestmark = pytest.mark.integration


def test_new_id_is_a_uuid4_string():
    value = new_id()

    assert isinstance(value, str)
    assert uuid.UUID(value).version == 4


def test_new_id_is_unique():
    assert len({new_id() for _ in range(200)}) == 200


def test_validate_id_accepts_a_freshly_minted_id():
    value = new_id()

    assert validate_id(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "../../etc/passwd",
        "..",
        "/absolute/path",
        "a/b",
        "a\\b",
        "",
        "   ",
        "not-a-uuid",
        "1234",
        "'; DROP TABLE patterns;--",
        "6c8a0f0e-0000-4000-8000-00000000000",  # one char short
        "6c8a0f0e-0000-4000-8000-0000000000000",  # one char long
        "6c8a0f0e_0000_4000_8000_000000000000",  # wrong separators
        "6C8A0F0E-0000-4000-8000-000000000000",  # not canonical lower-case
    ],
)
def test_validate_id_rejects_anything_that_is_not_a_canonical_uuid(value):
    with pytest.raises(InvalidIdentifierError):
        validate_id(value)


@pytest.mark.parametrize("value", [None, 123, b"6c8a0f0e", object()])
def test_validate_id_rejects_non_string_input(value):
    with pytest.raises(InvalidIdentifierError):
        validate_id(value)


def test_invalid_identifier_error_is_a_value_error():
    assert issubclass(InvalidIdentifierError, ValueError)


def test_error_message_does_not_echo_the_rejected_value():
    """Do not reflect attacker-controlled input back into logs/responses."""
    with pytest.raises(InvalidIdentifierError) as excinfo:
        validate_id("../../etc/passwd")

    assert "etc/passwd" not in str(excinfo.value)
