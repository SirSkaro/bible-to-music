from dataclasses import dataclass

from bible_music.app.view_validation import View


@dataclass(frozen=True)
class GeneratorChoiceView(View):
    label: str
    provider: str
    engine: str
    model: str | None
    selected: bool


@dataclass(frozen=True)
class PreferencesView(View):
    choices: tuple[GeneratorChoiceView, ...]


@dataclass(frozen=True)
class KeyStatusView(View):
    configured: bool
