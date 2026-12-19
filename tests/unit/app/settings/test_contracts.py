from dataclasses import FrozenInstanceError

import pytest

from bible_music.app.settings.commands import (
    RemoveKeyCommand,
    SaveKeyCommand,
    SelectGeneratorCommand,
    SupplyKeyCommand,
)
from bible_music.app.settings.queries import InspectKeyQuery, InspectPreferencesQuery
from bible_music.app.settings.views import (
    GeneratorChoiceView,
    KeyStatusView,
    PreferencesView,
)
from bible_music.domain.generation_request import GeneratorIdentity

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    ("value", "attribute"),
    [
        (InspectPreferencesQuery(), "provider"),
        (InspectKeyQuery(), "provider"),
        (
            SelectGeneratorCommand(GeneratorIdentity("apple", "macOS speech")),
            "generator",
        ),
        (SaveKeyCommand(""), "key"),
        (SupplyKeyCommand(), "provider"),
        (RemoveKeyCommand(), "provider"),
        (PreferencesView(()), "choices"),
        (
            GeneratorChoiceView("Speech", "apple", "macOS speech", None, True),
            "selected",
        ),
        (KeyStatusView(False), "configured"),
    ],
)
def test_settings_requests_and_views_are_immutable(
    value: object, attribute: str
) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, attribute, "changed")
