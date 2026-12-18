"""The exact input prepared for one approved performance."""

from dataclasses import dataclass

from .arrangement import Arrangement, ArrangementRevision


@dataclass(frozen=True)
class GenerationRequest:
    approval: ArrangementRevision
    generator: str
    lyrics: str
    prompt: str | None
    settings: str

    def __post_init__(self) -> None:
        if not all(
            value.strip() for value in (self.generator, self.lyrics, self.settings)
        ):
            raise ValueError(
                "A generation request needs a generator, lyrics and settings."
            )

    def require_approval(self, arrangement: Arrangement) -> None:
        if self.approval != arrangement.revision:
            raise ValueError(
                "The generation request names a different arrangement revision."
            )
        if self.prompt is not None and self.prompt != arrangement.treatment.prompt:
            raise ValueError("Send the approved prompt verbatim.")
