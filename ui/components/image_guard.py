"""Decode an uploaded photo once, safely, and report a corrupt one in Spanish.

Pillow opens lazily: a truncated file passes `Image.open` and only fails when the
pixels are read, and an oversized one raises `DecompressionBombError`. Every
view that needs the photo goes through here, so none of them can crash the page.
"""

from __future__ import annotations

import io
from typing import Optional

import streamlit as st
from PIL import Image

UNREADABLE_MESSAGE = (
    "No se pudo leer la imagen: el archivo está dañado, incompleto o no es un JPG o PNG válido. "
    "Cargue otra imagen."
)
TOO_LARGE_MESSAGE = (
    "No se pudo leer la imagen: es demasiado grande para procesarla de forma segura. "
    "Cargue una de menor resolución."
)


class UnreadableImage(ValueError):
    """The upload cannot be decoded; the message is operator-facing Spanish."""


def load_image(payload: bytes) -> Image.Image:
    """The fully decoded image, or :class:`UnreadableImage`."""
    try:
        image = Image.open(io.BytesIO(payload))
        image.load()  # a truncated file only fails here
    except Image.DecompressionBombError as exc:
        raise UnreadableImage(TOO_LARGE_MESSAGE) from exc
    except (OSError, ValueError, SyntaxError, EOFError) as exc:  # UnidentifiedImageError is an OSError
        raise UnreadableImage(UNREADABLE_MESSAGE) from exc
    return image


def load_or_report(payload: bytes) -> Optional[Image.Image]:
    """The decoded image; ``None`` after showing why it cannot be used."""
    try:
        return load_image(payload)
    except UnreadableImage as exc:
        st.error(str(exc))
        return None


__all__ = ["TOO_LARGE_MESSAGE", "UNREADABLE_MESSAGE", "UnreadableImage", "load_image", "load_or_report"]
