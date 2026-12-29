"""Presentation of intentions, independent of the manual request controls."""

from typing import NamedTuple


class Generator(NamedTuple):
    provider: str
    engine: str
    model: str | None

    @property
    def label(self) -> str:
        return " · ".join(part for part in self if part)


class Batch(NamedTuple):
    arrangement_id: str
    revision: str
    generator: Generator
    count: int
    automatic_review: bool

    @property
    def arrangement(self) -> str:
        return f"Arrangement {self.arrangement_id} · revision {self.revision}"

    @property
    def description(self) -> str:
        unit = "performances" if self.count > 1 else "performance"
        review = "Automatic blind review" if self.automatic_review else "Manual review"
        return (
            f"{self.count} {unit} · {self.generator.label} · {review}\n"
            f"{self.arrangement} · No work authorized"
        )


class ObjectiveInspection(NamedTuple):
    preferred: Generator
    saved: Batch | None


class ObjectiveVm(NamedTuple):
    arrangement: str
    generator: str
    count: int
    automatic_review: bool
    can_save: bool
    saved: str
    error: str


class ObjectiveState(NamedTuple):
    draft: Batch | None = None
    saved: Batch | None = None
    error: str = ""

    @classmethod
    def opened(
        cls, arrangement_id: str, revision: str, inspection: ObjectiveInspection
    ) -> "ObjectiveState":
        previous = inspection.saved
        return cls(
            Batch(
                arrangement_id,
                revision,
                inspection.preferred,
                previous.count if previous else 1,
                previous.automatic_review if previous else False,
            ),
            previous,
        )

    @property
    def changed(self) -> bool:
        return self.draft is not None and self.draft != self.saved

    def view(self) -> ObjectiveVm:
        draft = self.draft
        return ObjectiveVm(
            draft.arrangement if draft else "",
            draft.generator.label if draft else "",
            draft.count if draft else 1,
            draft.automatic_review if draft else False,
            self.changed,
            self.saved.description if self.saved else "",
            self.error,
        )
