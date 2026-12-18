from typing import Protocol

from ..commands import GenerateTakesCommand
from ..queries import GenerationOfferQuery
from ..views import GeneratedTakesView, GenerationOfferView


class GenerateTakesPort(Protocol):
    def __call__(self, command: GenerateTakesCommand) -> GeneratedTakesView: ...


class GetGenerationOfferPort(Protocol):
    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView: ...
