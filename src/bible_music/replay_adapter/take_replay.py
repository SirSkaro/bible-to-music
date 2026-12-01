"""Translate a local replay manifest into exact take and observation references."""

import json
import re
from hashlib import file_digest
from hmac import compare_digest
from pathlib import Path
from typing import NamedTuple, Optional

from bible_music.app.take_review.queries import AssessTakeQuery
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    ObservedWord,
    TimeSpan,
    TimingPrecision,
)


class ReplayFormatError(ValueError):
    """The replay manifest could not be read or describes invalid input."""


class _Replay(NamedTuple):
    query: AssessTakeQuery
    arrangement: Arrangement
    wav: Path


class TakeReplay:
    """Supply one prepared replay to the application and resolve its local WAV."""

    def __init__(self, manifest: Optional[Path]) -> None:
        self._replay = None if manifest is None else _read_replay(manifest)

    @property
    def query(self) -> Optional[AssessTakeQuery]:
        return None if self._replay is None else self._replay.query

    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        replay = self._for_revision(audio_revision)
        return Take(replay.arrangement.revision, audio_revision), replay.arrangement

    def audio_file(self, take_id: str, revision: str) -> Optional[Path]:
        try:
            replay = self._for_revision(AudioRevisionRef(take_id, revision))
            with replay.wav.open("rb") as wav:
                digest = file_digest(wav, "sha256").hexdigest()
        except (KeyError, OSError):
            return None
        return replay.wav if compare_digest(digest, revision) else None

    def _for_revision(self, revision: AudioRevisionRef) -> _Replay:
        replay = self._replay
        if replay is None or replay.query.audio_revision != revision:
            raise KeyError(revision)
        return replay


def _read_replay(path: Path) -> _Replay:
    try:
        manifest: object = json.loads(path.read_text(encoding="utf-8"))
        return _parse_replay(manifest, path.resolve().parent)
    except (OSError, KeyError, ValueError) as error:
        raise ReplayFormatError(
            f"Could not open replay {path.name!r}. {error}"
        ) from error


def _parse_replay(data: object, directory: Path) -> _Replay:
    match data:
        case {
            "format": "bible-music-replay-v1",
            "review_id": str(review_id),
            "audio": audio,
            "arrangement": arrangement,
            "observation": observation,
        }:
            revision, wav = _audio(audio, directory)
            return _Replay(
                AssessTakeQuery(review_id, revision, _observation(observation)),
                _arrangement(arrangement),
                wav,
            )
        case _:
            raise ValueError("Expected a bible-music-replay-v1 manifest.")


def _audio(data: object, directory: Path) -> tuple[AudioRevisionRef, Path]:
    match data:
        case {"take_id": str(take_id), "revision": str(revision), "file": str(name)}:
            if re.fullmatch(r"[^/\\\x00]+\.wav", name, re.IGNORECASE) is None:
                raise ValueError("Name a WAV in the same directory as the replay.")
            if re.fullmatch(r"[0-9a-f]{64}", revision) is None:
                raise ValueError("The audio revision must be the WAV's SHA-256 digest.")
            return AudioRevisionRef(take_id, revision), directory / name
        case _:
            raise ValueError("Expected an audio file, take ID, and audio revision.")


def _arrangement(data: object) -> Arrangement:
    match data:
        case {
            "id": str(arrangement_id),
            "revision": str(revision),
            "plan_id": str(plan_id),
            "plan_revision": str(plan_revision),
            "edition": str(edition),
            "start": int(start),
            "words": list(words),
            "placements": list(placements),
        }:
            if not all(isinstance(word, str) for word in words):
                raise ValueError("Supply normalized Scripture words as strings.")
            origin = _offset(start)
            return Arrangement(
                ArrangementRevision(arrangement_id, revision),
                SongPassage(
                    PassagePlanRevision(plan_id, plan_revision),
                    ScriptureRange(edition, origin, origin + len(words)),
                ),
                tuple(words),
                tuple(_placement(placement, edition) for placement in placements),
            )
        case _:
            raise ValueError(
                "Expected a versioned arrangement with ordered placements."
            )


def _placement(data: object, edition: str) -> LyricPlacement:
    match data:
        case {
            "section": str(section),
            "voice": str(voice),
            "start": int(start),
            "stop": int(stop),
            "repeat": bool(repeat),
        }:
            return LyricPlacement(
                section,
                voice,
                ScriptureRange(edition, _offset(start), _offset(stop)),
                repeat,
            )
        case _:
            raise ValueError(
                "Each lyric placement needs a section, voice, range, and repeat flag."
            )


def _observation(data: object) -> ListenerObservation:
    match data:
        case {
            "take_id": str(take_id),
            "audio_revision": str(revision),
            "listener": str(listener),
            "source": str(source),
            "words": list(words),
        }:
            return ListenerObservation(
                AudioRevisionRef(take_id, revision),
                listener,
                EvidenceSource[source],
                tuple(_observed_word(word) for word in words),
            )
        case _:
            raise ValueError(
                "Expected a listener observation for an exact audio revision."
            )


def _observed_word(data: object) -> ObservedWord:
    match data:
        case {"text": str(text), "timing_ms": timing, "precision": str(precision)}:
            return ObservedWord(text, _timing(timing), TimingPrecision[precision])
        case _:
            raise ValueError(
                "Each observed word needs text, timing, and timing precision."
            )


def _timing(data: object) -> Optional[TimeSpan]:
    match data:
        case None:
            return None
        case [int(start), int(end)]:
            return TimeSpan(_offset(start), _offset(end))
        case _:
            raise ValueError(
                "Word timing must be null or a start and end in milliseconds."
            )


def _offset(value: int) -> int:
    if isinstance(value, bool):
        raise ValueError("Word positions and times must be integers.")
    return value
