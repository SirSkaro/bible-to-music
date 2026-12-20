from dataclasses import replace
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import GenerationRejected
from bible_music.domain.arrangement import (
    Arrangement,
    LyricPlacement,
    RefrainPlacement,
    ScriptureEcho,
    ScriptureUse,
)
from bible_music.domain.creative_direction import Authority, Direction, Structure
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.generation_adapter.mureka import MurekaPreparation
from tests.fixtures.treatments import REPEATED_CHORUS, VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 5, 7))
VERSE = LyricPlacement("Verse", "Lead", SONG.scripture)
APPROVAL = Arrangement.create("4", SONG, ("Hear", "me!"), (VERSE,), VERSE_ONLY)


def test_fixed_prompt_limit_includes_outer_whitespace_and_keeps_the_voice_separate() -> (
    None
):
    artist = Mock()
    artist.lead_vocal.return_value = "male"
    generator = MurekaPreparation(artist)
    prompt = "  " + "é" * 1019 + "\n\u00a0 "
    fixed = Direction(Authority.FIXED, prompt)
    treatment = replace(
        VERSE_ONLY, brief=replace(VERSE_ONLY.brief, prompt=fixed), prompt=prompt
    )
    approval = replace(APPROVAL, treatment=treatment)
    identity = GeneratorIdentity("mureka", "song", "mureka-o2")
    assert generator.identity() == identity
    assert generator.performance_count() == 2
    assert generator.prepare(approval) == GenerationRequest(
        approval.revision,
        identity,
        "[Verse]\nHear me!",
        prompt,
        "Vocal preference · male",
        lead_vocal="male",
    )
    artist.lead_vocal.assert_called_once_with(approval)
    too_long = replace(VERSE_ONLY, prompt=prompt + " ")
    with pytest.raises(GenerationRejected, match=r"prompt.*1025.*1024"):
        generator.prepare(replace(APPROVAL, treatment=too_long))


def test_lyric_limit_counts_all_headings_separators_and_repeated_words() -> None:
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 5, 6))
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 6, 7))
    words = "é" * 4966
    approval = Arrangement.create(
        "5",
        SONG,
        ("Go", words),
        (chorus, verse, replace(chorus, origin=ScriptureUse.REPEAT)),
        REPEATED_CHORUS,
    )
    artist = Mock()
    artist.lead_vocal.return_value = "female"
    generator = MurekaPreparation(artist)
    request = generator.prepare(approval)
    assert request.lyrics == f"[Chorus]\nGo\n\n[Verse]\n{words}\n\n[Chorus]\nGo"
    assert len(request.lyrics) == 5000
    assert request.lead_vocal == "female"
    assert request.settings == "Vocal preference · female"
    longer = replace(approval.lyrics, scripture_words=("Go", words + "!"))
    with pytest.raises(GenerationRejected, match=r"lyrics.*5001.*5000"):
        generator.prepare(replace(approval, lyrics=longer))


@pytest.mark.parametrize(
    ("second", "conflict"),
    [
        (
            replace(VERSE, voice="Choir", origin=ScriptureUse.REPEAT, overlaps_with=0),
            "simultaneous",
        ),
        (replace(VERSE, voice="Choir", origin=ScriptureUse.REPEAT), "Lead"),
        (replace(VERSE, voice="Tenor", origin=ScriptureUse.REPEAT), "Lead"),
        (replace(VERSE, origin=ScriptureEcho(0)), "echo"),
    ],
)
def test_unsupported_placements_are_explained_without_flattening_the_approval(
    second: LyricPlacement,
    conflict: str,
) -> None:
    approval = Arrangement.create(
        "5", SONG, ("Hear", "me!"), (VERSE, second), VERSE_ONLY
    )
    artist = Mock()
    with pytest.raises(GenerationRejected, match=conflict):
        MurekaPreparation(artist).prepare(approval)
    artist.lead_vocal.assert_not_called()


def test_preserve_an_authorized_refrain_and_sequential_verse_lines() -> None:
    refrain = "Sing   again!"
    treatment = replace(
        VERSE_ONLY,
        structure=Structure.REFRAIN,
        brief=replace(VERSE_ONLY.brief, refrain=refrain),
    )
    approval = Arrangement.create(
        "6",
        SONG,
        ("Hear", "me!"),
        (
            VERSE,
            replace(VERSE, origin=ScriptureUse.REPEAT),
            RefrainPlacement("Refrain", "Lead", refrain),
        ),
        treatment,
    )
    artist = Mock()
    artist.lead_vocal.return_value = "female"
    assert MurekaPreparation(artist).prepare(approval).lyrics == (
        "[Verse]\nHear me!\nHear me!\n\n[Refrain]\nSing   again!"
    )


def test_an_unsupported_vocal_preference_is_never_silently_substituted() -> None:
    artist = Mock()
    artist.lead_vocal.return_value = "duet"
    with pytest.raises(GenerationRejected, match="female or male"):
        MurekaPreparation(artist).prepare(APPROVAL)


def test_consecutive_choruses_each_keep_their_own_heading() -> None:
    lead = b"Lead".decode()
    chorus = LyricPlacement("Chorus", lead, SONG.scripture)
    approval = Arrangement.create(
        "2",
        SONG,
        ("Hear", "me!"),
        (chorus, replace(chorus, origin=ScriptureUse.REPEAT)),
        REPEATED_CHORUS,
    )
    artist = Mock()
    artist.lead_vocal.return_value = "female"
    assert MurekaPreparation(artist).prepare(approval).lyrics == (
        "[Chorus]\nHear me!\n\n[Chorus]\nHear me!"
    )
