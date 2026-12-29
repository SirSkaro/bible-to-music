"""The producer's intention for one song passage."""

from dataclasses import dataclass
from typing import Self
from uuid import uuid4

from .arrangement import ArrangementRevision
from .generation_request import GeneratorIdentity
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
