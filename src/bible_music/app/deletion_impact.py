from dataclasses import astuple
from hashlib import sha256
from json import dumps

from bible_music.domain.production_deletion import DeletionImpact
from bible_music.domain.scripture import PassagePlanRevision

from .views import ArrangementRevisionView, DeletionImpactView, TakeAudioReferenceView


def plan_deletion_confirmation(
    plan: PassagePlanRevision, impact: DeletionImpact
) -> str:
    """Bind the preview to the plan and every affected identity, even at equal counts."""
    snapshot = dumps((astuple(plan), astuple(impact)))
    return sha256(snapshot.encode()).hexdigest()


def to_deletion_impact_view(impact: DeletionImpact) -> DeletionImpactView:
    return DeletionImpactView(
        take_ids=impact.take_ids,
        objective_ids=impact.objective_ids,
        audio_revisions=tuple(
            TakeAudioReferenceView(audio.take_id, audio.revision)
            for audio in impact.audio_revisions
        ),
        removed_arrangements=tuple(
            ArrangementRevisionView(arrangement.arrangement_id, arrangement.revision)
            for arrangement in impact.removed_arrangements
        ),
        retained_arrangements=tuple(
            ArrangementRevisionView(arrangement.arrangement_id, arrangement.revision)
            for arrangement in impact.retained_arrangements
        ),
        blind_review_ids=impact.blind_review_ids,
        rubric_review_ids=impact.rubric_review_ids,
        finalist_list_ids=impact.finalist_list_ids,
        encoded_recording_bytes_to_remove=impact.encoded_recording_bytes_to_remove,
    )
