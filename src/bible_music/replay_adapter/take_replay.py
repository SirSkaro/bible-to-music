"""Translate a local replay manifest into exact take and observation references."""

import json
import re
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

from .audio_files import read_verified_wav, wav_matches

_WAV_MISMATCH = "The WAV does not match this audio revision."


class ReplayFormatError(ValueError):
    """The replay manifest could not be read or describes invalid input."""


class _Replay(NamedTuple):
    query: AssessTakeQuery
    arrangement: Arrangement
    wav: Path


class _PreparedTake(NamedTuple):
    revision: AudioRevisionRef
    wav: Path
    arrangement: Arrangement


class TakeReplay:
    """Supply the exact take and arrangement from a prepared replay."""

    def __init__(self, manifest: Path) -> None:
        self._replay = _read_replay(manifest)

    @property
    def query(self) -> AssessTakeQuery:
        return self._replay.query

    @property
    def wav(self) -> Path:
        return self._replay.wav

    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        replay = self._replay
        if replay.query.audio_revision != audio_revision:
            raise KeyError(audio_revision)
        return Take(replay.arrangement.revision, audio_revision), replay.arrangement


class LiveTake:
    """Supply the take, arrangement and verified audio for a prepared live review."""

    def __init__(self, manifest: Path) -> None:
        self.revision, self.wav, self._arrangement = _read_prepared_take(manifest)

    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        if self.revision != audio_revision:
            raise KeyError(audio_revision)
        return Take(self._arrangement.revision, audio_revision), self._arrangement

    def read_audio(self, audio_revision: AudioRevisionRef) -> bytes:
        if audio_revision != self.revision:
            raise ReplayFormatError(_WAV_MISMATCH)
        try:
            audio = read_verified_wav(self.wav, audio_revision.revision)
        except OSError as error:
            raise ReplayFormatError("The take's WAV could not be read.") from error
        if audio is None:
            raise ReplayFormatError(_WAV_MISMATCH)
        return audio


class PreparedTakeSource:
    """Read a prepared live take for registration in the workbench."""

    def read(self, manifest_path: str) -> tuple[AudioRevisionRef, Arrangement, str]:
        prepared = _read_prepared_take(Path(manifest_path))
        if not prepared.revision.take_id.strip():
            raise ReplayFormatError("Supply a take ID to reopen this imported take.")
        if not wav_matches(prepared.wav, prepared.revision.revision):
            raise ReplayFormatError(
                "The take's WAV is unavailable or does not match this audio revision."
            )
        return prepared.revision, prepared.arrangement, str(prepared.wav)


def _read_prepared_take(manifest: Path) -> _PreparedTake:
    try:
        data: object = json.loads(manifest.read_text(encoding="utf-8"))
        return _parse_live_take(data, manifest.resolve().parent)
    except (OSError, KeyError, ValueError) as error:
        raise ReplayFormatError(
            f"Could not open take {manifest.name!r}. {error}"
        ) from error


def _parse_live_take(data: object, directory: Path) -> _PreparedTake:
    match data:
        case {
            "format": "bible-music-live-take-v1",
            "audio": audio,
            "arrangement": arrangement,
        }:
            revision, wav = _audio(audio, directory)
            return _PreparedTake(revision, wav, _arrangement(arrangement))
        case _:
            raise ValueError("Expected a bible-music-live-take-v1 manifest.")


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
