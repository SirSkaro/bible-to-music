from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.creative_direction import Authority, Direction
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from tests.fixtures.treatments import VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("test", 0, 2))
PROMPT = "  Piano — très doux.\n  Voix\u00a0seule.  "
APPROVAL = Arrangement.create(
    "3",
    SONG,
    ("Sing", "together."),
    (LyricPlacement("Verse", "Lead", SONG.scripture),),
    replace(
        VERSE_ONLY,
        brief=replace(VERSE_ONLY.brief, prompt=Direction(Authority.FIXED, PROMPT)),
        prompt=PROMPT,
    ),
)
REQUEST = GenerationRequest(
    APPROVAL.revision,
    GeneratorIdentity("local", "Studio"),
    "[Verse]\nSing together.",
    PROMPT,
    "Solo",
)


def test_a_request_keeps_the_approved_prompt_verbatim() -> None:
    reopened = replace(
        REQUEST, approval=replace(APPROVAL.revision), prompt=PROMPT.encode().decode()
    )
    reopened.require_approval(APPROVAL)
    with pytest.raises(FrozenInstanceError):
        REQUEST.lyrics = "Different words."


@pytest.mark.parametrize("change", [PROMPT.strip(), " " + PROMPT])
def test_removing_or_adding_spaces_changes_the_fixed_prompt(change: str) -> None:
    with pytest.raises(ValueError, match="verbatim"):
        replace(REQUEST, prompt=change).require_approval(APPROVAL)


def test_an_identical_treatment_does_not_make_approvals_interchangeable() -> None:
    other = replace(APPROVAL, revision=replace(APPROVAL.revision, revision="4"))
    with pytest.raises(ValueError, match="revision"):
        REQUEST.require_approval(other)


def test_speech_has_no_submitted_prompt() -> None:
    replace(REQUEST, prompt=None).require_approval(APPROVAL)


@pytest.mark.parametrize("field", ["lyrics", "generator", "settings", "lead_vocal"])
def test_generation_requires_an_inspectable_request(field: str) -> None:
    with pytest.raises(ValueError, match="request"):
        replace(REQUEST, **{field: "  "})


def test_a_generated_performance_needs_a_stable_identity_and_recording() -> None:
    result = GeneratedPerformance("local", b"wav")
    with pytest.raises(FrozenInstanceError):
        result.result_id = "other"
    with pytest.raises(ValueError, match="identity"):
        replace(result, result_id="  ")
    with pytest.raises(ValueError, match="recording"):
        replace(result, wav=b"")


def test_recovery_requires_the_same_provider_engine_and_model() -> None:
    original = GeneratorIdentity("mureka", "song", "mureka-o2")
    request = replace(REQUEST, generator=original)
    request.require_generator(replace(original))
    for different in (
        replace(original, provider="another"),
        replace(original, engine="cover"),
        replace(original, model="different"),
        replace(original, model=None),
    ):
        with pytest.raises(ValueError, match="original generator"):
            request.require_generator(different)


@pytest.mark.parametrize("field", ["provider", "engine", "model"])
def test_a_generator_can_omit_a_model_but_cannot_claim_a_blank_identity(
    field: str,
) -> None:
    speech = GeneratorIdentity("apple", "macOS speech")
    assert speech.model is None
    with pytest.raises(ValueError, match="identity"):
        replace(speech, **{field: " "})


def test_a_saved_generator_cannot_change_under_a_request() -> None:
    with pytest.raises(FrozenInstanceError):
        REQUEST.generator.model = "later"
