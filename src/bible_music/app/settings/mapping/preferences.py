from collections.abc import Mapping

from bible_music.domain.generation_request import GeneratorIdentity

from ..views import GeneratorChoiceView, PreferencesView


def preferences_view(
    choices: Mapping[GeneratorIdentity, str], selected: GeneratorIdentity
) -> PreferencesView:
    return PreferencesView(
        tuple(
            GeneratorChoiceView(
                label, key.provider, key.engine, key.model, key == selected
            )
            for key, label in choices.items()
        )
    )
