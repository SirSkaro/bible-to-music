from typing import Protocol

from ..commands import (
    CommissionNextRequestCommand,
    DelegateBatchCommand,
    GenerateTakesCommand,
    InterveneInBatchCommand,
    RecoverDueGenerationCommand,
    ResumeGenerationCommand,
)
from ..queries import (
    GenerationHistoryQuery,
    GenerationOfferQuery,
    InspectBatchQuery,
    InspectGenerationQuery,
    RecoveryScheduleQuery,
)
from ..views import (
    BatchAuthorityView,
    BatchInspectionView,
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


class InspectBatchPort(Protocol):
    def __call__(self, query: InspectBatchQuery) -> BatchInspectionView: ...


class DelegateBatchPort(Protocol):
    def __call__(self, command: DelegateBatchCommand) -> GenerationProgressView: ...


class CommissionNextRequestPort(Protocol):
    def __call__(
        self, command: CommissionNextRequestCommand
    ) -> GenerationProgressView: ...


class InterveneInBatchPort(Protocol):
    def __call__(self, command: InterveneInBatchCommand) -> BatchAuthorityView: ...
