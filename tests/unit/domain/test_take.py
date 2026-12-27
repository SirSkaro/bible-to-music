from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Repair, Take

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_each_new_take_has_a_distinct_identity_for_the_same_recording() -> None:
    arrangement = ArrangementRevision("arrangement", "1")

    checksum = "e" * 64
    first = Take.create(arrangement, checksum)
    second = Take.create(arrangement, checksum)

    assert first.original_audio.repair is None
    assert first.arrangement_revision == arrangement
    assert first.original_audio.sha256 == second.original_audio.sha256 == checksum
    first_ref = first.original_audio.ref
    second_ref = second.original_audio.ref
    assert first_ref.take_id != second_ref.take_id
    assert first_ref.revision != second_ref.revision
    assert UUID(first_ref.take_id).version == 4
    assert UUID(first_ref.revision).version == 4


def test_a_reconstituted_take_keeps_its_stored_identity_and_original_revision() -> None:
    arrangement = ArrangementRevision("arrangement", "1")

    checksum = "f" * 64
    restored = Take.reconstitute("stored-take", arrangement, "original", checksum)

    assert restored.original_audio.ref == AudioRevisionRef("stored-take", "original")
    assert restored.original_audio.repair is None
    assert restored.original_audio.sha256 == checksum
    assert restored.arrangement_revision == arrangement


def test_the_take_and_audio_reference_keep_the_original_identity() -> None:
    ref = AudioRevisionRef("take", "original")
    audio = AudioRevision(ref, "e" * 64)
    take = Take(ArrangementRevision("arrangement", "1"), audio)
    values = (
        (
            take,
            "original_audio",
            AudioRevision(AudioRevisionRef("take", "repair"), "f" * 64),
        ),
        (audio, "sha256", "f" * 64),
        (ref, "revision", "repair"),
    )

    for value, name, alternative in values:
        with pytest.raises(FrozenInstanceError):
            setattr(value, name, alternative)


def test_a_producer_records_a_repair_as_another_revision_of_the_take() -> None:
    arrangement = ArrangementRevision("arrangement", "1")
    take = Take.create(arrangement, "e" * 64)
    original = take.original_audio

    repaired = take.record_repair(original.ref, "f" * 64, 3000, (500, 2300))

    assert take.revisions == (original,)
    assert repaired.arrangement_revision == arrangement
    assert repaired.original_audio == original
    kept_original, revision = repaired.revisions
    assert kept_original == original
    assert revision.ref.take_id == original.ref.take_id
    assert revision.ref != original.ref
    assert revision.sha256 == "f" * 64
    assert revision.repair == Repair(original.ref, 3000, (500, 2300))
    with pytest.raises(FrozenInstanceError):
        revision.repair.parent = revision.ref


def test_a_producer_can_keep_two_repairs_of_the_original_and_improve_one() -> None:
    arrangement = ArrangementRevision("arrangement", "1")
    initial_id = "-".join(("recorded", "take"))
    take = Take.reconstitute(initial_id, arrangement, "original", "a" * 64)
    original = take.original_audio.ref
    take = take.record_repair(original, "b" * 64, 3000, (0, 2999))
    first = take.revisions[-1].ref
    take = take.record_repair(original, "c" * 64, 3000, ())
    take = take.record_repair(first, "d" * 64, 3000, (500,))

    restored = Take.reconstitute(
        "recorded-take", arrangement, "original", "a" * 64, take.repairs
    )

    assert restored.revisions == take.revisions
    assert tuple(revision.repair for revision in restored.repairs) == (
        Repair(original, 3000, (0, 2999)),
        Repair(original, 3000),
        Repair(first, 3000, (500,)),
    )
    assert (
        restored.audio_revision(AudioRevisionRef("recorded-take", first.revision))
        == restored.repairs[0]
    )
    with pytest.raises(KeyError):
        restored.audio_revision(AudioRevisionRef("different-take", first.revision))


def test_a_repair_cannot_reopen_before_its_parent_even_if_both_are_present() -> None:
    arrangement = ArrangementRevision("arrangement", "1")
    original = AudioRevisionRef("take", "original")
    parent = AudioRevision(
        AudioRevisionRef("take", "first"), "b" * 64, Repair(original, 3000)
    )
    child = AudioRevision(
        AudioRevisionRef("take", "second"), "c" * 64, Repair(parent.ref, 3000)
    )

    with pytest.raises(ValueError, match="registered parent"):
        Take.reconstitute("take", arrangement, "original", "a" * 64, (child, parent))


@pytest.mark.parametrize(
    "parent",
    [AudioRevisionRef("take", "missing"), AudioRevisionRef("other", "original")],
)
def test_a_repair_needs_a_registered_parent_of_the_same_take(
    parent: AudioRevisionRef,
) -> None:
    take = Take.reconstitute(
        "take", ArrangementRevision("arrangement", "1"), "original", "a" * 64
    )

    with pytest.raises(ValueError, match="registered parent revision"):
        take.record_repair(parent, "b" * 64, 3000, ())


@pytest.mark.parametrize(
    ("reference", "error"),
    [
        (AudioRevisionRef("earlier", "repair"), "same take"),
        (AudioRevisionRef("unrelated", "repair"), "same take"),
        (AudioRevisionRef("take", "original"), "distinct identity"),
    ],
)
def test_a_take_cannot_reopen_with_foreign_or_duplicate_revisions(
    reference: AudioRevisionRef,
    error: str,
) -> None:
    parent = AudioRevisionRef("take", "original")
    repair = AudioRevision(reference, "b" * 64, Repair(parent, 3000))

    with pytest.raises(ValueError, match=error):
        Take.reconstitute(
            "take",
            ArrangementRevision("arrangement", "1"),
            "original",
            "a" * 64,
            (repair,),
        )


@pytest.mark.parametrize("duration", [None, 0, -1])
def test_a_repaired_revision_requires_a_playable_duration(duration: int | None) -> None:
    with pytest.raises(ValueError, match="positive recording duration"):
        Repair(AudioRevisionRef("take", "original"), duration)


@pytest.mark.parametrize("join", [-1, 3000, 3001])
def test_a_join_cue_must_be_inside_the_repaired_recording(join: int) -> None:
    take = Take.create(ArrangementRevision("arrangement", "1"), "a" * 64)

    with pytest.raises(ValueError, match="inside the repaired recording"):
        take.record_repair(take.original_audio.ref, "b" * 64, 3000, (join,))


def test_a_short_recording_can_carry_its_first_millisecond_as_a_join_cue() -> None:
    take = Take.create(ArrangementRevision("arrangement", "1"), "a" * 64)

    repaired = take.record_repair(take.original_audio.ref, "b" * 64, 1, (0,))

    assert repaired.revisions[-1].repair == Repair(take.original_audio.ref, 1, (0,))


def test_a_repair_requires_a_parent_even_without_join_cues() -> None:
    with pytest.raises(ValueError, match="parent audio revision"):
        Repair(None, 3000)


def test_a_take_cannot_reopen_with_two_original_recordings() -> None:
    extra = AudioRevision(AudioRevisionRef("take", "second"), "b" * 64)
    with pytest.raises(ValueError, match="registered parent"):
        Take.reconstitute(
            "take",
            ArrangementRevision("arrangement", "1"),
            "original",
            "a" * 64,
            (extra,),
        )


def test_a_repair_cannot_be_the_original_recording() -> None:
    reference = AudioRevisionRef("take", "original")
    repaired = AudioRevision(
        reference, "a" * 64, Repair(AudioRevisionRef("take", "earlier"), 3000)
    )
    with pytest.raises(
        ValueError, match="original audio revision cannot have a parent"
    ):
        Take(ArrangementRevision("arrangement", "1"), repaired)
