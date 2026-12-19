from collections.abc import Mapping

from bible_music.domain.generation_request import GeneratorIdentity

from .commands import SelectGeneratorCommand
from .mapping.preferences import preferences_view
from .ports.outbound import WorkspacePreferences
from .queries import InspectPreferencesQuery
from .views import PreferencesView


class GeneratorPreferences:
    def __init__(
        self,
        store: WorkspacePreferences,
        choices: Mapping[GeneratorIdentity, str],
        default: GeneratorIdentity,
    ) -> None:
        self._store = store
        self.choices = choices
        self._default = default

    def current(self) -> GeneratorIdentity:
        return self._store.preferred_generator() or self._default

    def label(self, generator: GeneratorIdentity) -> str:
        return self.choices.get(generator, generator.engine)

    def select(self, generator: GeneratorIdentity) -> None:
        if generator not in self.choices:
            raise ValueError("Select an available generator.")
        self._store.save_preference(generator)


class InspectPreferences:
    def __init__(self, preferences: GeneratorPreferences) -> None:
        self._preferences = preferences

    def __call__(self, query: InspectPreferencesQuery) -> PreferencesView:
        return preferences_view(self._preferences.choices, self._preferences.current())


class SelectGenerator:
    def __init__(self, preferences: GeneratorPreferences) -> None:
        self._preferences = preferences

    def __call__(self, command: SelectGeneratorCommand) -> PreferencesView:
        self._preferences.select(command.generator)
        return preferences_view(self._preferences.choices, command.generator)
