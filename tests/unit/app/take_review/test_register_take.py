from hashlib import sha256
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import RegisterTakeCommand
from bible_music.app.take_review.errors import (
    RecordingLimitReached,
    TakeReviewInputNotFound,
)
from bible_music.app.take_review.ports.outbound import (
    ArrangementLookup,
    RecordingStorageReader,
    TakeReviewLookup,
    TakeWriter,
    WavReader,
)
from bible_music.app.take_review.register_take import RegisterTake
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.take_review import ListenerObservation

pytestmark = [pytest.mark.unit, pytest.mark.q2]

_ARRANGEMENT = ArrangementRevision("arrangement", "1")
_COMMAND = RegisterTakeCommand(_ARRANGEMENT, "take.wav")


@pytest.mark.parametrize("used_bytes", [100, 101])
def test_pausing_new_takes_at_the_limit_avoids_reading_or_registering_a_wav(
    used_bytes: int,
) -> None:
    storage = create_autospec(RecordingStorageReader, instance=True)
    storage.read_recording_storage.return_value = WorkspaceRecordingStorage(
        RecordingLimit(100), used_bytes, ()
    )
    lookup = create_autospec(ArrangementLookup, instance=True)
    writer = create_autospec(TakeWriter, instance=True)
    wavs = create_autospec(WavReader, instance=True)

    with pytest.raises(
        RecordingLimitReached, match="Workspace recording limit reached"
    ):
        RegisterTake(storage, lookup, writer, wavs)(_COMMAND)

    wavs.read.assert_not_called()
    writer.register_take.assert_not_called()


def test_a_new_take_can_be_recorded_with_one_byte_to_spare(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    source, observation = registered_take
    prior, arrangement = source.load(observation.audio_revision)
    storage = create_autospec(RecordingStorageReader, instance=True)
    storage.read_recording_storage.return_value = WorkspaceRecordingStorage(
        RecordingLimit(100), 99, ()
    )
    lookup = create_autospec(ArrangementLookup, instance=True)
    lookup.find_arrangement.return_value = arrangement
    writer = create_autospec(TakeWriter, instance=True)
    wavs = create_autospec(WavReader, instance=True)
    wavs.read.return_value = (b"a full performance", 1000)

    result = RegisterTake(storage, lookup, writer, wavs)(_COMMAND)

    lookup.find_arrangement.assert_called_once_with(_ARRANGEMENT)
    wavs.read.assert_called_once_with("take.wav")
    take = writer.register_take.call_args.args[0]
    writer.register_take.assert_called_once_with(take, b"a full performance")
    assert take.original_audio.sha256 == sha256(b"a full performance").hexdigest()
    assert result.take_id != prior.original_audio.ref.take_id
    assert (result.arrangement_id, result.arrangement_revision) == ("arrangement", "1")
    (revision,) = result.audio_revisions
    assert (
        revision.revision == result.audio_revision == take.original_audio.ref.revision
    )
    assert revision.parent_revision is None


def test_a_take_needs_its_exact_arrangement_to_be_available() -> None:
    storage = create_autospec(RecordingStorageReader, instance=True)
    storage.read_recording_storage.return_value = WorkspaceRecordingStorage(
        RecordingLimit(None), 0, ()
    )
    lookup = create_autospec(ArrangementLookup, instance=True)
    lookup.find_arrangement.side_effect = KeyError(_ARRANGEMENT)
    writer = create_autospec(TakeWriter, instance=True)
    wavs = create_autospec(WavReader, instance=True)

    with pytest.raises(
        TakeReviewInputNotFound, match="Arrangement 'arrangement' revision '1'"
    ):
        RegisterTake(storage, lookup, writer, wavs)(_COMMAND)

    writer.register_take.assert_not_called()
