from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.creative_direction import Authority, Direction
from bible_music.domain.generation_request import GenerationRequest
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
    APPROVAL.revision, "Studio", "[Verse]\nSing together.", PROMPT, "Solo"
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


@pytest.mark.parametrize("field", ["lyrics", "generator", "settings"])
def test_generation_requires_an_inspectable_request(field: str) -> None:
    with pytest.raises(ValueError, match="request"):
        replace(REQUEST, **{field: "  "})
