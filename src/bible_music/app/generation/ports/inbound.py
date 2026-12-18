from typing import Protocol

from ..commands import GenerateTakeCommand
from ..queries import GenerationOfferQuery
from ..views import GeneratedTakeView, GenerationOfferView


class GenerateTakePort(Protocol):
    def __call__(self, command: GenerateTakeCommand) -> GeneratedTakeView: ...


class GetGenerationOfferPort(Protocol):
    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView: ...
