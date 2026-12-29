from bible_music.app.song_passage_view import to_song_passage_view
from bible_music.app.views import ArrangementRevisionView
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.production_objective import ProductionObjective

from ..views import GeneratorView, ProductionObjectiveView


def generator_view(generator: GeneratorIdentity) -> GeneratorView:
    return GeneratorView(generator.provider, generator.engine, generator.model)


def objective_view(objective: ProductionObjective) -> ProductionObjectiveView:
    approval = objective.approval
    return ProductionObjectiveView(
        objective.objective_id,
        to_song_passage_view(objective.song),
        ArrangementRevisionView(approval.arrangement_id, approval.revision),
        generator_view(objective.generator),
        objective.performances,
        objective.automatic_review,
    )
