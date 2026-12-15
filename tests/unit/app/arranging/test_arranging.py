import pytest

from bible_music.app.arranging.arranging import (
    ApproveArrangement,
    ArrangementPreview,
    LatestArrangement,
    PreviewArrangement,
)
from bible_music.app.arranging.commands import (
    ApproveArrangementCommand,
    PreviewArrangementCommand,
)
from bible_music.app.arranging.queries import LatestArrangementQuery
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
)
from bible_music.domain.artist_proposal import ArtistProposal
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    ProducerBrief,
    Structure,
    Treatment,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 6, 10))
WORDS = ("At", "dawn", "sing", "joyfully.")
BRIEF = ProducerBrief(
    Direction(Authority.FIXED, Structure.TERMINAL.value),
    Direction(Authority.FIXED, "Acoustic folk"),
    Direction(Authority.DELEGATED),
)
PROPOSAL = ArtistProposal(
    Structure.TERMINAL,
    "Acoustic folk",
    "Soft fingerpicking",
    (
        LyricPlacement("Verse", "Lead", ScriptureRange("edition", 6, 8)),
        LyricPlacement("Chorus", "Choir", ScriptureRange("edition", 8, 10)),
    ),
)


class SongWords:
    def song_words(self, song: SongPassage) -> tuple[str, ...]:
        return {SONG: WORDS}[song]


class RecordedArtist:
    def propose(
        self, song: SongPassage, words: tuple[str, ...], brief: ProducerBrief
    ) -> ArtistProposal:
        return {(SONG, WORDS, BRIEF): PROPOSAL}[song, words, brief]


def test_preview_shows_the_proposed_treatment_and_placement_of_every_word() -> None:
    preview = PreviewArrangement(SongWords(), RecordedArtist(), ArrangementPreview())
    view = preview(PreviewArrangementCommand(SONG, BRIEF))
    assert (view.structure, view.genre, view.prompt) == (
        "Single terminal chorus",
        "Acoustic folk",
        "Soft fingerpicking",
    )
    assert [
        (line.section, line.voice, line.text, line.start, line.stop)
        for line in view.placements
    ] == [
        ("Verse", "Lead", "At dawn", 6, 8),
        ("Chorus", "Choir", "sing joyfully.", 8, 10),
    ]


class Approvals:
    def __init__(self) -> None:
        self.saved: list[Arrangement] = []

    def save_arrangement(self, arrangement: Arrangement) -> None:
        self.saved.append(arrangement)


def test_approve_saves_the_exact_preview_with_its_brief() -> None:
    session = ArrangementPreview()
    preview = PreviewArrangement(SongWords(), RecordedArtist(), session)
    shown = preview(PreviewArrangementCommand(SONG, BRIEF))
    approvals = Approvals()
    approved = ApproveArrangement(approvals, session)(
        ApproveArrangementCommand(
            SongPassage(SONG.plan_revision, SONG.scripture),
            shown.arrangement_id.encode().decode(),
        )
    )
    assert approved == shown
    (saved,) = approvals.saved
    assert saved.revision == ArrangementRevision(shown.arrangement_id, "1")
    assert saved.treatment == Treatment(
        BRIEF, Structure.TERMINAL, "Acoustic folk", "Soft fingerpicking"
    )
    assert saved.song_passage == SONG
    assert saved.scripture_words == WORDS
    assert saved.placements == PROPOSAL.placements


OTHER = SongPassage(PassagePlanRevision("plan", "3"), SONG.scripture)


@pytest.mark.parametrize(
    "song", [SONG, OTHER], ids=["superseded preview", "different song revision"]
)
def test_approval_rejects_a_stale_or_mismatched_selection(song: SongPassage) -> None:
    session = ArrangementPreview()
    preview = PreviewArrangement(SongWords(), RecordedArtist(), session)
    shown = preview(PreviewArrangementCommand(SONG, BRIEF))
    if song == SONG:
        preview(PreviewArrangementCommand(SONG, BRIEF))
    approvals = Approvals()
    approve = ApproveArrangement(approvals, session)
    with pytest.raises(ValueError, match="Preview"):
        approve(ApproveArrangementCommand(song, shown.arrangement_id))
    assert not approvals.saved


def test_missing_song_invalidates_a_pending_preview() -> None:
    session = ArrangementPreview()
    preview = PreviewArrangement(SongWords(), RecordedArtist(), session)
    shown = preview(PreviewArrangementCommand(SONG, BRIEF))
    with pytest.raises(ValueError, match="song passage"):
        preview(PreviewArrangementCommand(OTHER, BRIEF))
    with pytest.raises(ValueError, match="Preview"):
        ApproveArrangement(Approvals(), session)(
            ApproveArrangementCommand(SONG, shown.arrangement_id)
        )


def test_a_deleted_plan_cannot_be_approved_from_an_old_preview() -> None:
    class DeletedSong:
        def save_arrangement(self, arrangement: Arrangement) -> None:
            raise KeyError(arrangement.song_passage)

    session = ArrangementPreview()
    shown = PreviewArrangement(SongWords(), RecordedArtist(), session)(
        PreviewArrangementCommand(SONG, BRIEF)
    )
    with pytest.raises(ValueError, match="song passage"):
        ApproveArrangement(DeletedSong(), session)(
            ApproveArrangementCommand(SONG, shown.arrangement_id)
        )


def test_reopen_latest_approval_for_only_the_requested_plan_revision() -> None:
    saved = Arrangement.create(
        "4",
        SONG,
        WORDS,
        PROPOSAL.placements,
        Treatment(BRIEF, Structure.TERMINAL, "Acoustic folk", "Soft fingerpicking"),
    )

    class Catalog:
        def latest_arrangement(self, song: SongPassage) -> Arrangement | None:
            return {SONG: saved}.get(song)

    latest = LatestArrangement(Catalog())
    assert latest(LatestArrangementQuery(OTHER)).arrangement is None
    reopened = latest(LatestArrangementQuery(SONG)).arrangement
    assert reopened.arrangement_id == saved.revision.arrangement_id
    assert reopened.revision == "4"
    assert reopened.prompt == "Soft fingerpicking"


@pytest.mark.parametrize("wrong_id", ["0" * 33, "z" * 33])
def test_a_different_proposal_id_cannot_approve_the_pending_arrangement(
    wrong_id: str,
) -> None:
    session = ArrangementPreview()
    PreviewArrangement(SongWords(), RecordedArtist(), session)(
        PreviewArrangementCommand(SONG, BRIEF)
    )
    with pytest.raises(ValueError, match="Preview"):
        ApproveArrangement(Approvals(), session)(
            ApproveArrangementCommand(SONG, wrong_id)
        )


def test_no_approval_without_a_preview() -> None:
    with pytest.raises(ValueError, match="Preview"):
        ApproveArrangement(Approvals(), ArrangementPreview())(
            ApproveArrangementCommand(SONG, "unseen")
        )
