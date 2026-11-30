from dataclasses import dataclass, replace

import pytest

from bible_music.app.view_validation import View

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@dataclass(frozen=True)
class ExampleView(View):
    title: str
    note: str | None
    positions: tuple[int, ...]
    labels: frozenset[str]


@pytest.mark.parametrize(
    ("field", "value"),
    [("title", None), ("positions", (None,)), ("labels", frozenset({None}))],
)
def test_a_view_requires_present_values_for_fields_and_collection_members(
    field: str, value: object
) -> None:
    view = ExampleView("review", "short note", (0,), frozenset({"verse"}))

    with pytest.raises(TypeError, match=rf"ExampleView\.{field} requires a value"):
        replace(view, **{field: value})


def test_a_view_accepts_absent_optional_values_and_empty_collections() -> None:
    view = ExampleView("review", None, (), frozenset())

    assert view.note is None
