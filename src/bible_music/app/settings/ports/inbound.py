from typing import Protocol

from ..commands import (
    RemoveKeyCommand,
    SaveKeyCommand,
    SelectGeneratorCommand,
    SupplyKeyCommand,
)
from ..queries import InspectKeyQuery, InspectPreferencesQuery
from ..views import KeyStatusView, PreferencesView


class InspectPreferencesPort(Protocol):
    def __call__(self, query: InspectPreferencesQuery) -> PreferencesView: ...


class SelectGeneratorPort(Protocol):
    def __call__(self, command: SelectGeneratorCommand) -> PreferencesView: ...


class InspectKeyPort(Protocol):
    def __call__(self, query: InspectKeyQuery) -> KeyStatusView: ...


class SaveKeyPort(Protocol):
    def __call__(self, command: SaveKeyCommand) -> KeyStatusView: ...


class RemoveKeyPort(Protocol):
    def __call__(self, command: RemoveKeyCommand) -> KeyStatusView: ...


class SupplyKeyPort(Protocol):
    def __call__(self, command: SupplyKeyCommand) -> KeyStatusView: ...
