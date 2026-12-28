from typing import Protocol

from ..commands import (
    GenerateTakesCommand,
    RecoverDueGenerationCommand,
    ResumeGenerationCommand,
)
from ..queries import (
    GenerationHistoryQuery,
    GenerationOfferQuery,
    InspectGenerationQuery,
    RecoveryScheduleQuery,
)
from ..views import (
    GenerationHistoryView,
    GenerationInspectionView,
    GenerationOfferView,
    GenerationProgressView,
    RecoveryCheckView,
    RecoveryScheduleView,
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


class GetRecoverySchedulePort(Protocol):
    def __call__(self, query: RecoveryScheduleQuery) -> RecoveryScheduleView: ...


class RecoverDueGenerationPort(Protocol):
    def __call__(self, command: RecoverDueGenerationCommand) -> RecoveryCheckView: ...
