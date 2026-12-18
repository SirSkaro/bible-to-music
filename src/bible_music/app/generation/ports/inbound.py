from typing import Protocol

from ..commands import GenerateTakesCommand, ResumeGenerationCommand
from ..queries import GenerationOfferQuery
from ..views import GenerationOfferView, GenerationProgressView


class GenerateTakesPort(Protocol):
    def __call__(self, command: GenerateTakesCommand) -> GenerationProgressView: ...


class GetGenerationOfferPort(Protocol):
    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView: ...


class ResumeGenerationPort(Protocol):
    def __call__(self, command: ResumeGenerationCommand) -> GenerationProgressView: ...
