from typing import Protocol

from ..commands import GenerateTakesCommand, ResumeGenerationCommand
from ..queries import (
    GenerationHistoryQuery,
    GenerationOfferQuery,
    InspectGenerationQuery,
)
from ..views import (
    GenerationHistoryView,
    GenerationInspectionView,
    GenerationOfferView,
    GenerationProgressView,
)


class GenerateTakesPort(Protocol):
    def __call__(self, command: GenerateTakesCommand) -> GenerationProgressView: ...


class GetGenerationHistoryPort(Protocol):
    def __call__(self, query: GenerationHistoryQuery) -> GenerationHistoryView: ...


class GetGenerationOfferPort(Protocol):
    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView: ...


class ResumeGenerationPort(Protocol):
    def __call__(self, command: ResumeGenerationCommand) -> GenerationProgressView: ...


class InspectGenerationPort(Protocol):
    def __call__(self, query: InspectGenerationQuery) -> GenerationInspectionView: ...
