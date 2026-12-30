"""The producer's intention for one song passage."""

from dataclasses import dataclass, replace
from functools import cached_property
from typing import Self
from uuid import uuid4

from .arrangement import ArrangementRevision
from .generation_request import GeneratorIdentity
from .production_run import GenerationQuote, PaidOperation, Usage
from .scripture import SongPassage


@dataclass(frozen=True)
class ProductionObjective:
    """A fixed batch counts commissioned performances independently of delivery.

    The target can exceed the run's remaining attempts. Saving the intention
    grants no authority to commission performances or review recordings.
    """

    objective_id: str
    song: SongPassage
    approval: ArrangementRevision
    generator: GeneratorIdentity
    performances: int
    automatic_review: bool

    def __post_init__(self) -> None:
        if not self.objective_id.strip() or not isinstance(self.song, SongPassage):
            raise ValueError("An objective needs an identity and a song passage.")
        if (
            not isinstance(self.approval, ArrangementRevision)
            or not self.approval.arrangement_id.strip()
            or not self.approval.revision.strip()
        ):
            raise ValueError("Choose an exact arrangement revision.")
        if not isinstance(self.generator, GeneratorIdentity):
            raise ValueError("Choose a generator.")
        if not isinstance(self.automatic_review, bool):
            raise ValueError("Choose whether to review the originals automatically.")
        if (
            not isinstance(self.performances, int)
            or isinstance(self.performances, bool)
            or self.performances < 1
        ):
            raise ValueError("Choose a positive whole number of performances.")

    @classmethod
    def create(
        cls,
        song: SongPassage,
        approval: ArrangementRevision,
        generator: GeneratorIdentity,
        performances: int,
        automatic_review: bool,
    ) -> Self:
        return cls(
            uuid4().hex, song, approval, generator, performances, automatic_review
        )

    @classmethod
    def reconstitute(
        cls,
        objective_id: str,
        song: SongPassage,
        approval: ArrangementRevision,
        generator: GeneratorIdentity,
        performances: int,
        automatic_review: bool,
    ) -> Self:
        return cls(
            objective_id, song, approval, generator, performances, automatic_review
        )


@dataclass(frozen=True)
class BatchAuthority:
    """Project the objective over just its linked operations.

    For target N, commissioned A and held H, free choices are N − A − H.
    Acceptance transfers H to A without changing the remainder. Rejection
    releases H. Delivery and settlement after acceptance change neither.
    """

    objective: ProductionObjective
    terms: GenerationQuote | None = None
    operations: tuple[PaidOperation, ...] = ()

    @cached_property
    def usage(self) -> Usage:
        count = Usage(self.objective.performances, 0, 0)
        for operation in self.operations:
            if self.terms is None or operation.reservation.work != self.terms.work:
                raise ValueError("A batch operation must match the delegation.")
            count = operation.count(count, self.terms.work.choices)
        return count

    def __post_init__(self) -> None:
        if self.terms is not None and (
            self.terms.work.song != self.objective.song
            or self.terms.request.approval != self.objective.approval
            or self.terms.request.generator != self.objective.generator
        ):
            raise ValueError(
                "Use the saved song, approval and generator for this objective."
            )
        if self.usage.remaining < 0:
            raise ValueError("The batch exceeds its performance target.")

    def delegate(self, terms: GenerationQuote) -> Self:
        if self.terms is not None:
            raise ValueError("This batch is already delegated.")
        return replace(self, terms=terms)

    def require_proposal(self, quote: GenerationQuote) -> GenerationQuote:
        """Return the authorized ceiling for a matching local proposal.

        A catalog preview may omit a discount. Only a checked price can
        exercise this authority, and that price must fit the ceiling.
        """
        if self.terms is None:
            raise ValueError("Delegate the batch before commissioning a request.")
        if (
            quote.request != self.terms.request
            or quote.work != self.terms.work
            or quote.price.basis != self.terms.price.basis
        ):
            raise ValueError("The delegated request or price basis changed.")
        self._require_room(quote.work.choices)
        return self.terms

    def require_request(self, quote: GenerationQuote) -> None:
        ceiling = self.require_proposal(quote)
        if quote.price.amount > ceiling.price.amount:
            raise ValueError("Price exceeds the delegated ceiling.")

    def _require_room(self, choices: int) -> None:
        usage = self.usage
        if not usage.remaining:
            if usage.held:
                raise ValueError("Batch awaiting acceptance.")
            raise ValueError("Batch complete.")
        if choices > usage.remaining:
            raise ValueError(
                f"Request requires {choices} performances with {usage.remaining} remaining in this batch."
            )
