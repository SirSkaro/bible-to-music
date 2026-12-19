from dataclasses import replace
from unittest.mock import Mock

import pytest

from bible_music.app.settings.commands import SelectGeneratorCommand
from bible_music.app.settings.preferences import (
    GeneratorPreferences,
    InspectPreferences,
    SelectGenerator,
)
from bible_music.app.settings.queries import InspectPreferencesQuery
from bible_music.app.settings.views import GeneratorChoiceView
from bible_music.domain.generation_request import GeneratorIdentity

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SPEECH = GeneratorIdentity("apple", "macOS speech")
SONG = GeneratorIdentity("mureka", "song", "mureka-o2")


def test_selection_survives_label_changes_and_unknown_choices_cannot_override_it() -> (
    None
):
    store = Mock()
    store.preferred_generator.return_value = None
    choices = {SPEECH: "Speech", SONG: "O2"}
    preferences = GeneratorPreferences(store, choices, SPEECH)
    inspect = InspectPreferences(preferences)
    query = InspectPreferencesQuery()
    assert inspect(query).choices == (
        GeneratorChoiceView("Speech", "apple", "macOS speech", None, True),
        GeneratorChoiceView("O2", "mureka", "song", "mureka-o2", False),
    )
    choose = SelectGenerator(preferences)
    assert choose(SelectGeneratorCommand(SONG)).choices[1].selected
    with pytest.raises(ValueError, match="generator"):
        choose(SelectGeneratorCommand(replace(SONG, provider="other")))
    store.save_preference.assert_called_once_with(SONG)
    store.preferred_generator.return_value = replace(SONG)
    renamed = GeneratorPreferences(store, {SPEECH: "Speech", SONG: "New label"}, SPEECH)
    assert InspectPreferences(renamed)(query).choices[1] == GeneratorChoiceView(
        "New label", "mureka", "song", "mureka-o2", True
    )
    store.preferred_generator.return_value = replace(SONG, provider="other")
    assert renamed.current() == GeneratorIdentity("other", "song", "mureka-o2")
    assert not any(
        choice.selected for choice in InspectPreferences(renamed)(query).choices
    )


def test_preference_labels_are_for_display_only() -> None:
    preferences = GeneratorPreferences(Mock(), {SPEECH: "Local speech"}, SPEECH)
    assert preferences.label(SPEECH) == "Local speech"
    assert preferences.label(SONG) == "song"
