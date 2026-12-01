import json
from pathlib import Path
from unittest.mock import patch

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import EvidenceSource, ObservedWord, TimeSpan
from bible_music.replay_adapter.take_replay import ReplayFormatError, TakeReplay

pytestmark = [pytest.mark.unit, pytest.mark.q1]
REVISION = "a" * 64
MANIFEST = Path("a-replay.json")


@pytest.fixture
def manifest() -> dict[str, object]:
    return {
        "format": "bible-music-replay-v1",
        "review_id": "review-a",
        "audio": {"take_id": "take-a", "revision": REVISION, "file": "TAKE.WAV"},
        "arrangement": {
            "id": "arrangement-a",
            "revision": "arrangement-1",
            "plan_id": "plan-a",
            "plan_revision": "plan-2",
            "edition": "edition-a",
            "start": 10,
            "words": ["we", "sing", "with", "joy", "give", "thanks"],
            "placements": [
                {
                    "section": "Verse",
                    "voice": "lead",
                    "start": 10,
                    "stop": 14,
                    "repeat": False,
                },
                {
                    "section": "Chorus",
                    "voice": "lead",
                    "start": 14,
                    "stop": 16,
                    "repeat": False,
                },
                {
                    "section": "Chorus",
                    "voice": "lead",
                    "start": 14,
                    "stop": 16,
                    "repeat": True,
                },
            ],
        },
        "observation": {
            "take_id": "take-a",
            "audio_revision": REVISION,
            "listener": "recorded listener",
            "source": "ISOLATED_VOCAL",
            "words": [
                {"text": "we", "timing_ms": [0, 200], "precision": "PRECISE"},
                {"text": "sing", "timing_ms": None, "precision": "PRECISE"},
            ],
        },
    }


def read_replay(manifest: object) -> TakeReplay:
    with patch.object(Path, "read_text", return_value=json.dumps(manifest)):
        return TakeReplay(MANIFEST)


def test_replay_reads_exact_revisions_lyrics_and_recorded_evidence(
    manifest: dict[str, object],
) -> None:
    replay = read_replay(manifest)
    reference = AudioRevisionRef("take-a", REVISION)

    take, arrangement = replay.load(reference)
    assert take.original_audio == reference
    assert (
        take.arrangement_revision
        == arrangement.revision
        == ArrangementRevision("arrangement-a", "arrangement-1")
    )
    assert tuple(word.text for word in arrangement.expected_words()) == (
        "we",
        "sing",
        "with",
        "joy",
        "give",
        "thanks",
        "give",
        "thanks",
    )
    assert arrangement.song_passage.scripture.start == 10
    assert arrangement.song_passage.scripture.stop == 16
    assert replay.query is not None
    assert replay.query.review_id == "review-a"
    assert (
        replay.query.audio_revision
        == replay.query.observation.audio_revision
        == reference
    )
    assert replay.query.observation.listener == "recorded listener"
    assert replay.query.observation.source is EvidenceSource.ISOLATED_VOCAL
    assert replay.query.observation.words == (
        ObservedWord("we", TimeSpan(0, 200)),
        ObservedWord("sing"),
    )


@pytest.mark.parametrize(
    "reference",
    (AudioRevisionRef("take-b", REVISION), AudioRevisionRef("take-a", "b" * 64)),
)
def test_replay_lookup_requires_both_parts_of_the_audio_reference(
    manifest: dict[str, object], reference: AudioRevisionRef
) -> None:
    replay = read_replay(manifest)

    with pytest.raises(KeyError, match=reference.revision):
        replay.load(reference)


def test_saved_review_mode_requires_no_replay_files() -> None:
    replay = TakeReplay(None)

    assert replay.query is None
    assert replay.audio_file("take-a", REVISION) is None


@pytest.mark.parametrize(
    ("section", "field", "value", "message"),
    [
        (None, "format", "bible-music-replay-v2", "Expected a bible-music-replay-v1"),
        (None, "audio", [], "Expected an audio file"),
        ("audio", "file", "../take.wav", "Name a WAV in the same directory"),
        ("audio", "file", "take.mp3", "Name a WAV in the same directory"),
        ("audio", "revision", "original", "SHA-256 digest"),
        (None, "arrangement", [], "Expected a versioned arrangement"),
        ("arrangement", "start", True, "positions and times must be integers"),
        ("arrangement", "words", ["we", 1], "Scripture words as strings"),
        ("arrangement", "placements", [{"section": "Chorus"}], "Each lyric placement"),
        (None, "observation", [], "Expected a listener observation"),
        ("observation", "source", "STEREO", "STEREO"),
        ("observation", "words", [{"text": "we"}], "Each observed word"),
        (
            "observation",
            "words",
            [{"text": "we", "timing_ms": [10], "precision": "PRECISE"}],
            "Word timing must be null",
        ),
        (
            "observation",
            "words",
            [{"text": "we", "timing_ms": [20, 10], "precision": "PRECISE"}],
            "needs ordered nonnegative bounds",
        ),
    ],
)
def test_replay_reports_invalid_manifest_data(
    manifest: dict[str, object],
    section: str | None,
    field: str,
    value: object,
    message: str,
) -> None:
    fields = manifest if section is None else manifest[section]
    assert isinstance(fields, dict)
    fields[field] = value

    with pytest.raises(ReplayFormatError, match=message):
        read_replay(manifest)


def test_replay_reports_unreadable_manifest() -> None:
    with (
        patch.object(Path, "read_text", side_effect=FileNotFoundError("missing")),
        pytest.raises(ReplayFormatError, match=r"a-replay\.json.*missing"),
    ):
        TakeReplay(MANIFEST)


def test_replay_reports_malformed_json() -> None:
    with (
        patch.object(Path, "read_text", return_value="{"),
        pytest.raises(
            ReplayFormatError, match=r"a-replay\.json.*Expecting property name"
        ),
    ):
        TakeReplay(MANIFEST)
