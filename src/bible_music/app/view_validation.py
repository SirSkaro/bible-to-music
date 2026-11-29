"""Required-value validation shared by immutable application views."""

from dataclasses import fields
from types import NoneType
from typing import cast, get_args, get_origin, get_type_hints


class View:
    def __post_init__(self) -> None:
        annotations = get_type_hints(type(self))
        for field in fields(type(self)):
            _require_value(
                getattr(self, field.name),
                annotations[field.name],
                f"{type(self).__name__}.{field.name}",
            )


def _require_value(value: object, annotation: object, field_path: str) -> None:
    if isinstance(value, NoneType):
        if NoneType not in get_args(annotation):
            raise TypeError(f"{field_path} requires a value")
    elif get_origin(annotation) in (tuple, frozenset):
        item_type = next(iter(get_args(annotation)))
        for item in cast(tuple[object, ...] | frozenset[object], value):
            _require_value(item, item_type, field_path)
