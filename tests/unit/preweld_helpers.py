"""Shared helpers for the pre-weld advisor tests."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from typing import Iterator, List

from modules.preweld_advisor import Measure, Recommendation


def options(rec: Recommendation) -> List:
    return [rec.primary, *rec.alternatives]


def option(rec: Recommendation, designation: str):
    for candidate in options(rec):
        if candidate.designation == designation:
            return candidate
    raise AssertionError(
        f"{designation} not offered; got {[o.designation for o in options(rec)]}"
    )


def designations(rec: Recommendation) -> List[str]:
    return [o.designation for o in options(rec)]


def iter_measures(obj) -> Iterator[Measure]:
    if isinstance(obj, Measure):
        yield obj
    elif is_dataclass(obj) and not isinstance(obj, type):
        for field in fields(obj):
            yield from iter_measures(getattr(obj, field.name))
    elif isinstance(obj, (tuple, list)):
        for item in obj:
            yield from iter_measures(item)


def iter_source_ids(obj) -> Iterator[str]:
    if is_dataclass(obj) and not isinstance(obj, type):
        for field in fields(obj):
            value = getattr(obj, field.name)
            if field.name == "source_ids":
                yield from value
            else:
                yield from iter_source_ids(value)
    elif isinstance(obj, (tuple, list)):
        for item in obj:
            yield from iter_source_ids(item)


def codes(items) -> List[str]:
    return [item.code for item in items]


def span(measure: Measure):
    return (measure.minimum, measure.maximum)
