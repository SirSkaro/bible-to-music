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
from bible_music.app.arranging.errors import ArrangementStorageError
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
LATER_REVISION = SongPassage(PassagePlanRevision("plan", "3"), SONG.scripture)
WORDS = ("At", "dawn", "sing", "joyfully.")
BRIEF = ProducerBrief(
    Direction(Authority.FIXED, Structure.TERMINAL.value),
    Direction(Authority.FIXED, "Acoustic folk"),
    Direction(Authority.DELEGATED),
)
REQUEST = PreviewArrangementCommand(SONG, BRIEF)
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


class Approvals:
    def __init__(self) -> None:
        self.saved: list[Arrangement] = []
        self.next_failure: Exception | None = None

    def save_arrangement(self, arrangement: Arrangement) -> None:
        failure, self.next_failure = self.next_failure, None
        if failure is not None:
            raise failure
        self.saved.append(arrangement)


@pytest.fixture
def session() -> ArrangementPreview:
    return ArrangementPreview()


@pytest.fixture
def preview(session: ArrangementPreview) -> PreviewArrangement:
    return PreviewArrangement(SongWords(), RecordedArtist(), session)


@pytest.fixture
def approvals() -> Approvals:
    return Approvals()


@pytest.fixture
def approve(session: ArrangementPreview, approvals: Approvals) -> ApproveArrangement:
    return ApproveArrangement(approvals, session)


def test_preview_shows_the_proposed_treatment_and_placement_of_every_word(
    preview: PreviewArrangement,
) -> None:
    view = preview(REQUEST)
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


def test_approve_saves_the_exact_preview_with_its_brief(
    preview: PreviewArrangement, approve: ApproveArrangement, approvals: Approvals
) -> None:
    shown = preview(REQUEST)
    selected_song = SongPassage(
        PassagePlanRevision("plan", "2"), ScriptureRange("edition", 6, 10)
    )
    approved = approve(ApproveArrangementCommand(selected_song, shown.arrangement_id))
    assert approved == shown
    (saved,) = approvals.saved
    assert saved.revision == ArrangementRevision(shown.arrangement_id, "1")
    assert saved.treatment == Treatment(
        BRIEF, Structure.TERMINAL, "Acoustic folk", "Soft fingerpicking"
    )
    assert saved.song_passage == SONG
    assert saved.scripture_words == WORDS
    assert saved.placements == PROPOSAL.placements


def test_a_preview_can_be_approved_only_once(
    preview: PreviewArrangement, approve: ApproveArrangement, approvals: Approvals
) -> None:
    shown = preview(REQUEST)
    command = ApproveArrangementCommand(SONG, shown.arrangement_id)
    approve(command)
    with pytest.raises(ValueError, match="Preview"):
        approve(command)
    assert len(approvals.saved) == 1


def test_no_approval_without_a_preview(
    approve: ApproveArrangement, approvals: Approvals
) -> None:
    with pytest.raises(ValueError, match="Preview"):
        approve(ApproveArrangementCommand(SONG, "unseen"))
    assert not approvals.saved


def test_a_stale_approval_leaves_the_new_proposal_available(
    preview: PreviewArrangement, approve: ApproveArrangement, approvals: Approvals
) -> None:
    first = preview(REQUEST)
    replacement = preview(REQUEST)
    with pytest.raises(ValueError, match="Preview"):
        approve(ApproveArrangementCommand(SONG, first.arrangement_id))
    assert not approvals.saved
    assert (
        approve(ApproveArrangementCommand(SONG, replacement.arrangement_id))
        == replacement
    )


@pytest.mark.parametrize(
    "other_song",
    [
        pytest.param(
            SongPassage(PassagePlanRevision("other", "2"), SONG.scripture), id="plan"
        ),
        pytest.param(LATER_REVISION, id="plan revision"),
        pytest.param(
            SongPassage(SONG.plan_revision, ScriptureRange("other", 6, 10)),
            id="edition",
        ),
        pytest.param(
            SongPassage(SONG.plan_revision, ScriptureRange("edition", 10, 13)),
            id="next song",
        ),
    ],
)
def test_the_proposal_id_cannot_authorize_a_different_song_passage(
    preview: PreviewArrangement,
    approve: ApproveArrangement,
    approvals: Approvals,
    other_song: SongPassage,
) -> None:
    shown = preview(REQUEST)
    with pytest.raises(ValueError, match="Preview"):
        approve(ApproveArrangementCommand(other_song, shown.arrangement_id))
    assert not approvals.saved


def test_a_failed_replacement_invalidates_the_previous_preview(
    preview: PreviewArrangement, approve: ApproveArrangement, approvals: Approvals
) -> None:
    shown = preview(REQUEST)
    with pytest.raises(ValueError, match="song passage"):
        preview(PreviewArrangementCommand(LATER_REVISION, BRIEF))
    with pytest.raises(ValueError, match="Preview"):
        approve(ApproveArrangementCommand(SONG, shown.arrangement_id))
    assert not approvals.saved


def test_a_failed_save_requires_a_fresh_preview_even_after_the_store_recovers(
    preview: PreviewArrangement, approve: ApproveArrangement, approvals: Approvals
) -> None:
    shown = preview(REQUEST)
    command = ApproveArrangementCommand(SONG, shown.arrangement_id)
    approvals.next_failure = ArrangementStorageError("Could not save the arrangement.")
    with pytest.raises(ArrangementStorageError, match="save"):
        approve(command)
    with pytest.raises(ValueError, match="Preview"):
        approve(command)
    assert not approvals.saved

    fresh = preview(REQUEST)
    approve(ApproveArrangementCommand(SONG, fresh.arrangement_id))
    (saved,) = approvals.saved
    assert saved.revision.arrangement_id == fresh.arrangement_id


def test_a_deleted_plan_invalidates_the_preview_during_approval(
    preview: PreviewArrangement, approve: ApproveArrangement, approvals: Approvals
) -> None:
    shown = preview(REQUEST)
    command = ApproveArrangementCommand(SONG, shown.arrangement_id)
    approvals.next_failure = KeyError(SONG)
    with pytest.raises(ValueError, match="song passage"):
        approve(command)
    with pytest.raises(ValueError, match="Preview"):
        approve(command)
    assert not approvals.saved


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
    assert latest(LatestArrangementQuery(LATER_REVISION)).arrangement is None
    reopened = latest(LatestArrangementQuery(SONG)).arrangement
    assert reopened.arrangement_id == saved.revision.arrangement_id
    assert reopened.revision == "4"
    assert reopened.prompt == "Soft fingerpicking"
