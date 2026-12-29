from dataclasses import dataclass

from bible_music.app.view_validation import View
from bible_music.app.views import ArrangementRevisionView, SongPassageView


@dataclass(frozen=True)
class GeneratorView(View):
    provider: str
    engine: str
    model: str | None


@dataclass(frozen=True)
class ProductionObjectiveView(View):
    objective_id: str
    song: SongPassageView
    approval: ArrangementRevisionView
    generator: GeneratorView
    performances: int
    automatic_review: bool


@dataclass(frozen=True)
class ObjectiveInspectionView(View):
    preferred: GeneratorView
    saved: ProductionObjectiveView | None
