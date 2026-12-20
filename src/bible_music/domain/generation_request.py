"""The exact input prepared for one approved performance."""

from dataclasses import dataclass

from .arrangement import Arrangement, ArrangementRevision


@dataclass(frozen=True)
class GeneratorIdentity:
    provider: str
    engine: str
    model: str | None = None

    def __post_init__(self) -> None:
        if (
            not self.provider.strip()
            or not self.engine.strip()
            or (self.model is not None and not self.model.strip())
        ):
            raise ValueError("Incomplete generator identity.")


@dataclass(frozen=True)
class GenerationRequest:
    approval: ArrangementRevision
    generator: GeneratorIdentity
    lyrics: str
    prompt: str | None
    settings: str
    lead_vocal: str | None = None

    def __post_init__(self) -> None:
        if self.lead_vocal is not None and not self.lead_vocal.strip():
            raise ValueError("A generation request cannot specify a blank lead vocal.")
        if not isinstance(self.generator, GeneratorIdentity) or not all(
            value.strip() for value in (self.lyrics, self.settings)
        ):
            raise ValueError(
                "A generation request needs a generator, lyrics and settings."
            )

    def require_generator(self, identity: GeneratorIdentity) -> None:
        if identity != self.generator:
            raise ValueError("Reopen with the original generator.")

    def require_approval(self, arrangement: Arrangement) -> None:
        if self.approval != arrangement.revision:
            raise ValueError(
                "The generation request names a different arrangement revision."
            )
        if self.prompt is not None and self.prompt != arrangement.treatment.prompt:
            raise ValueError("Send the approved prompt verbatim.")


@dataclass(frozen=True)
class GeneratedPerformance:
    """One available recording, identified within its generation operation."""

    result_id: str
    wav: bytes

    def __post_init__(self) -> None:
        if not self.result_id.strip():
            raise ValueError("A performance needs a result identity.")
        if not self.wav:
            raise ValueError("A performance needs a recording.")
