from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.passage_plan import (
    BibleEdition,
    BoundaryConflictKind,
    PassagePlan,
    PassagePlanApproval,
    PermittedEnding,
    PlannedSongPassage,
    ScriptureWord,
    SongBoundaryPolicy,
    WordEnding,
    preview_source_passage,
)
from bible_music.domain.scripture import ScriptureRange

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.fixture
def edition() -> BibleEdition:
    return BibleEdition(
        "synthetic",
        (
            ScriptureWord("At", "1:1"),
            ScriptureWord("dawn", "1:1"),
            ScriptureWord("the", "1:1"),
            ScriptureWord("singers", "1:1"),
            ScriptureWord("gathered", "1:1", verse_end=True),
            ScriptureWord("beside", "1:2"),
            ScriptureWord("the", "1:2"),
            ScriptureWord("river;", "1:2", WordEnding.SEMICOLON, verse_end=True),
            ScriptureWord("then", "1:3"),
            ScriptureWord("the", "1:3"),
            ScriptureWord("bells", "1:3"),
            ScriptureWord("rang.", "1:3", WordEnding.SENTENCE),
            ScriptureWord("The", "1:3"),
            ScriptureWord("choir", "1:3"),
            ScriptureWord("waited;", "1:3", WordEnding.SEMICOLON),
            ScriptureWord("everyone", "1:3"),
            ScriptureWord("listened.", "1:3", WordEnding.SENTENCE, verse_end=True),
            ScriptureWord("Dr.", "1:4"),
            ScriptureWord("Vale", "1:4"),
            ScriptureWord("called,", "1:4"),
            ScriptureWord("“Ready?”", "1:4", WordEnding.SENTENCE, verse_end=True),
        ),
    )


def test_producer_pins_a_semicolon_at_a_verse_end(edition: BibleEdition) -> None:
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 0, 21),
        SongBoundaryPolicy(
            PermittedEnding.SENTENCE_OR_SEMICOLON, require_verse_end=True
        ),
        pins=frozenset({8}),
    )

    assert preview.conflicts == ()
    assert preview.pins == frozenset({8})
    assert [boundary.position for boundary in preview.legal_cuts] == [8, 17]
    assert preview.song_passages == (
        ScriptureRange(edition.id, 0, 8),
        ScriptureRange(edition.id, 8, 21),
    )


@pytest.mark.parametrize(
    ("additional", "ends"),
    [
        ((), (12, 17)),
        ((8,), (8, 12, 17)),
        ((15,), (12, 15, 17)),
        ((8, 15), (8, 12, 15, 17)),
    ],
    ids=["pin-only", "before", "after", "both-sides"],
)
def test_a_pin_leaves_each_other_legal_cut_independent(
    edition: BibleEdition, additional: tuple[int, ...], ends: tuple[int, ...]
) -> None:
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 0, 17),
        SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
        pins=frozenset({12}),
        cuts=frozenset(additional),
    )
    assert tuple(song.stop for song in preview.song_passages) == ends


def test_a_legal_pin_cannot_rescue_a_sentence_ending_inside_the_last_verse(
    edition: BibleEdition,
) -> None:
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 0, 12),
        SongBoundaryPolicy(
            PermittedEnding.SENTENCE_OR_SEMICOLON, require_verse_end=True
        ),
        pins=frozenset({8}),
    )
    assert [cut.position for cut in preview.legal_cuts] == [8]
    assert preview.song_passages == ()
    (conflict,) = preview.conflicts
    assert (conflict.kind, conflict.position) == (BoundaryConflictKind.SOURCE_END, 12)


def test_switching_to_sentence_endings_reports_the_pin_and_leaves_it_in_place(
    edition: BibleEdition,
) -> None:
    source = ScriptureRange(edition.id, 0, 21)
    preview = preview_source_passage(
        edition,
        source,
        SongBoundaryPolicy(PermittedEnding.SENTENCE, require_verse_end=True),
        pins=frozenset({8}),
    )

    assert preview.source == source
    assert preview.pins == frozenset({8})
    assert preview.song_passages == ()
    (conflict,) = preview.conflicts
    assert (conflict.kind, conflict.position) == (BoundaryConflictKind.PIN, 8)
    assert (conflict.boundary.before.text, conflict.boundary.before.verse) == (
        "river;",
        "1:2",
    )
    assert conflict.boundary.after.text == "then"
    assert [cut.position for cut in conflict.legal_alternatives] == [17]


@pytest.mark.parametrize("pin", [False, True])
def test_a_sentence_can_end_inside_a_verse_unless_a_verse_end_is_required(
    edition: BibleEdition, pin: bool
) -> None:
    source = ScriptureRange(edition.id, 0, 21)
    pinned = frozenset({12}) if pin else frozenset()
    proposed = frozenset() if pin else frozenset({12})
    sentence_only = preview_source_passage(
        edition, source, SongBoundaryPolicy(PermittedEnding.SENTENCE), pinned, proposed
    )
    preview = preview_source_passage(
        edition,
        source,
        SongBoundaryPolicy(PermittedEnding.SENTENCE, require_verse_end=True),
        pinned,
        proposed,
    )

    assert sentence_only.song_passages == (
        ScriptureRange(edition.id, 0, 12),
        ScriptureRange(edition.id, 12, 21),
    )
    assert preview.song_passages == ()
    (conflict,) = preview.conflicts
    assert conflict.kind == (
        BoundaryConflictKind.PIN if pin else BoundaryConflictKind.PROPOSED_CUT
    )
    assert (
        conflict.position,
        conflict.boundary.before.text,
        conflict.boundary.after.text,
    ) == (
        12,
        "rang.",
        "The",
    )
    assert [cut.position for cut in conflict.legal_alternatives] == [17]


def test_source_ending_mid_sentence_is_invalid_with_no_internal_cuts(
    edition: BibleEdition,
) -> None:
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 0, 5),
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
    )

    assert preview.song_passages == ()
    assert preview.legal_cuts == ()
    (conflict,) = preview.conflicts
    assert (conflict.kind, conflict.position, conflict.boundary.before.text) == (
        BoundaryConflictKind.SOURCE_END,
        5,
        "gathered",
    )
    assert [cut.position for cut in conflict.legal_alternatives] == [12, 17, 21]


def test_a_valid_source_fits_in_one_song_even_when_earlier_endings_are_legal(
    edition: BibleEdition,
) -> None:
    source = ScriptureRange(edition.id, 0, 17)
    preview = preview_source_passage(
        edition,
        source,
        SongBoundaryPolicy(
            PermittedEnding.SENTENCE_OR_SEMICOLON, require_verse_end=True
        ),
    )

    assert preview.conflicts == ()
    assert preview.song_passages == (source,)
    assert [cut.position for cut in preview.legal_cuts] == [8]


@pytest.mark.parametrize(
    ("ending", "verse_required", "positions"),
    [
        (PermittedEnding.ANY_WORD, False, list(range(1, 21))),
        (PermittedEnding.ANY_WORD, True, [5, 8, 17]),
        (PermittedEnding.SENTENCE, False, [12, 17]),
        (PermittedEnding.SENTENCE, True, [17]),
        (PermittedEnding.SENTENCE_OR_SEMICOLON, False, [8, 12, 15, 17]),
        (PermittedEnding.SENTENCE_OR_SEMICOLON, True, [8, 17]),
    ],
)
def test_preview_uses_edition_endings_including_abbreviations_and_quoted_questions(
    edition: BibleEdition,
    ending: PermittedEnding,
    verse_required: bool,
    positions: list[int],
) -> None:
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 0, 21),
        SongBoundaryPolicy(ending, verse_required),
    )
    assert [cut.position for cut in preview.legal_cuts] == positions
    assert preview.conflicts == ()
    assert edition.boundary_at(21).before.text == "“Ready?”"
    assert edition.boundary_at(21).after is None


def test_preview_partitions_a_source_that_starts_mid_verse(
    edition: BibleEdition,
) -> None:
    source = ScriptureRange(edition.id, 6, 17)
    preview = preview_source_passage(
        edition,
        source,
        SongBoundaryPolicy(PermittedEnding.ANY_WORD),
        pins=frozenset({12}),
        cuts=frozenset({12, 16, 7}),
    )
    assert preview.conflicts == ()
    assert preview.song_passages == (
        ScriptureRange(edition.id, 6, 7),
        ScriptureRange(edition.id, 7, 12),
        ScriptureRange(edition.id, 12, 16),
        ScriptureRange(edition.id, 16, 17),
    )
    assert [cut.position for cut in preview.legal_cuts] == list(range(7, 17))


def test_preview_reports_all_out_of_range_cuts_and_the_invalid_terminal_endpoint(
    edition: BibleEdition,
) -> None:
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 2, 14),
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
        cuts=frozenset({-1, 0, 2, 14, 22}),
    )

    assert preview.song_passages == ()
    assert [(conflict.kind, conflict.position) for conflict in preview.conflicts] == [
        (BoundaryConflictKind.PROPOSED_CUT, -1),
        (BoundaryConflictKind.PROPOSED_CUT, 0),
        (BoundaryConflictKind.PROPOSED_CUT, 2),
        (BoundaryConflictKind.PROPOSED_CUT, 14),
        (BoundaryConflictKind.PROPOSED_CUT, 22),
        (BoundaryConflictKind.SOURCE_END, 14),
    ]
    assert [conflict.boundary is not None for conflict in preview.conflicts] == [
        False,
        False,
        True,
        True,
        False,
        True,
    ]
    assert [cut.position for cut in preview.conflicts[-1].legal_alternatives] == [
        12,
        17,
        21,
    ]


def test_invalid_end_at_the_end_of_the_loaded_edition_has_only_earlier_alternatives(
    edition: BibleEdition,
) -> None:
    edition = BibleEdition(edition.id, edition.words[:14])
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 6, 14),
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
    )
    (conflict,) = preview.conflicts
    assert [cut.position for cut in conflict.legal_alternatives] == [12]


@pytest.mark.parametrize("source", [("other", 0, 21), ("synthetic", 0, 22)])
def test_preview_requires_a_source_range_in_the_selected_edition(
    edition: BibleEdition, source: tuple[str, int, int]
) -> None:
    with pytest.raises(ValueError, match="must exist in the selected Bible edition"):
        preview_source_passage(
            edition,
            ScriptureRange(*source),
            SongBoundaryPolicy(PermittedEnding.ANY_WORD),
        )


def test_only_the_edition_value_needs_to_match_the_source(
    edition: BibleEdition,
) -> None:
    source = ScriptureRange(b"synthetic".decode(), 0, 21)
    policy = SongBoundaryPolicy(PermittedEnding.SENTENCE)
    assert preview_source_passage(edition, source, policy).song_passages == (source,)
    with pytest.raises(ValueError, match="must exist in the selected Bible edition"):
        preview_source_passage(BibleEdition("earlier", edition.words), source, policy)


def test_preview_can_suggest_the_final_word_of_an_edition_for_an_earlier_invalid_end(
    edition: BibleEdition,
) -> None:
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 17, 20),
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
    )
    (conflict,) = preview.conflicts
    (alternative,) = conflict.legal_alternatives
    assert (alternative.position, alternative.before.text, alternative.after) == (
        21,
        "“Ready?”",
        None,
    )


def test_the_first_word_has_its_own_boundary_and_adjacent_context(
    edition: BibleEdition,
) -> None:
    boundary = edition.boundary_at(1)
    assert (boundary.position, boundary.before.text, boundary.after.text) == (
        1,
        "At",
        "dawn",
    )


def test_the_final_boundary_of_a_long_edition_has_no_following_word() -> None:
    words = (ScriptureWord("word", "1:1"),) * 300
    edition = BibleEdition("synthetic", words)
    position = int("300")
    assert edition.boundary_at(position).after is None


def test_producer_can_approve_three_hundred_words_as_one_song() -> None:
    lines = ("We sing for joy.",) * 75
    words = tuple(
        ScriptureWord(text, f"1:{verse}", WordEnding.SENTENCE, verse_end=True)
        if text.endswith(".")
        else ScriptureWord(text, f"1:{verse}")
        for verse, line in enumerate(lines, 1)
        for text in line.split()
    )
    source = ScriptureRange("synthetic", 0, 300)
    plan = PassagePlan.create(
        BibleEdition(source.edition, words),
        source,
        "1:1–75",
        SongBoundaryPolicy(PermittedEnding.SENTENCE, require_verse_end=True),
        translation="Synthetic",
        pasted_text=" ".join(f"{verse} {line}" for verse, line in enumerate(lines, 1)),
    )

    assert plan.approval.song_passages == (
        PlannedSongPassage(source, WordEnding.SENTENCE, verse_end=True),
    )
    assert plan.approval.scripture.words == words


def test_the_policy_and_preview_keep_immutable_positions_and_conflict_evidence(
    edition: BibleEdition,
) -> None:
    policy = SongBoundaryPolicy(PermittedEnding.SENTENCE)
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 0, 21),
        policy,
        pins=frozenset({8}),
    )
    (conflict,) = preview.conflicts
    values = (
        (preview, "pins", frozenset()),
        (policy, "require_verse_end", True),
        (preview, "conflicts", ()),
        (conflict, "position", 9),
        (conflict.boundary, "position", 9),
        (conflict.boundary.before, "text", "elsewhere"),
        (edition, "id", "other"),
    )
    for value, field, alternative in values:
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, alternative)


def test_approving_a_passage_plan_binds_its_pins_and_song_passages_to_a_revision(
    edition: BibleEdition,
) -> None:
    source = ScriptureRange(edition.id, 0, 21)
    plan = PassagePlan.create(
        edition,
        source,
        "1:1–1:4",
        SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
        pins=frozenset({8}),
        cuts=frozenset({12}),
        translation="Synthetic translation",
        pasted_text="1 At dawn the singers gathered 2 beside the river; "
        "3 then the bells rang. The choir waited; everyone listened. "
        "4 Dr. Vale called, “Ready?”",
    )

    assert plan.plan_id
    assert plan.approval.revision
    assert plan.approval.reference == "1:1–1:4"
    assert plan.pins == frozenset({8})
    assert tuple(song.scripture for song in plan.approval.song_passages) == (
        ScriptureRange(edition.id, 0, 8),
        ScriptureRange(edition.id, 8, 12),
        ScriptureRange(edition.id, 12, 21),
    )
    assert tuple(
        (song.ending, song.verse_end) for song in plan.approval.song_passages
    ) == (
        (WordEnding.SEMICOLON, True),
        (WordEnding.SENTENCE, False),
        (WordEnding.SENTENCE, True),
    )


@pytest.fixture
def approved_plan(edition: BibleEdition) -> PassagePlan:
    return PassagePlan.create(
        edition,
        ScriptureRange(edition.id, 0, 21),
        "1:1–1:4",
        SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
        pins=frozenset({8}),
        translation="Synthetic translation",
        pasted_text="1 At dawn the singers gathered 2 beside the river; "
        "3 then the bells rang. The choir waited; everyone listened. "
        "4 Dr. Vale called, “Ready?”",
    )


def test_a_passage_plan_cannot_be_restored_without_approval(
    approved_plan: PassagePlan,
) -> None:
    with pytest.raises(ValueError, match="approval"):
        PassagePlan.reconstitute(
            approved_plan.plan_id,
            approved_plan.source,
            approved_plan.policy,
            approved_plan.pins,
            None,
        )


def test_a_reopened_passage_plan_preserves_its_identity_and_approved_songs(
    approved_plan: PassagePlan,
) -> None:
    approval = approved_plan.approval
    reopened = PassagePlan.reconstitute(
        approved_plan.plan_id,
        approved_plan.source,
        approved_plan.policy,
        approved_plan.pins,
        approval,
    )

    assert reopened == approved_plan
    for value, field, alternative in (
        (reopened, "pins", frozenset()),
        (approval, "revision", "other"),
        (approval.song_passages[0], "verse_end", False),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, alternative)


@pytest.mark.parametrize(
    ("reference", "revision"),
    [("", "recorded-revision"), ("1:1–1:4", "")],
)
def test_a_reopened_passage_plan_requires_its_source_label_and_revision(
    approved_plan: PassagePlan, reference: str, revision: str
) -> None:
    approval = approved_plan.approval
    with pytest.raises(ValueError, match="revision and source reference"):
        PassagePlan.reconstitute(
            approved_plan.plan_id,
            approved_plan.source,
            approved_plan.policy,
            approved_plan.pins,
            PassagePlanApproval(
                revision, reference, approval.song_passages, approval.scripture
            ),
        )


def test_a_reopened_passage_plan_rejects_a_gap_in_the_recorded_partition(
    approved_plan: PassagePlan,
) -> None:
    approval = approved_plan.approval
    first, last = approval.song_passages
    damaged_last = PlannedSongPassage(
        ScriptureRange("synthetic", 9, 21), last.ending, last.verse_end
    )
    with pytest.raises(ValueError, match="cover the source passage once in order"):
        PassagePlan.reconstitute(
            approved_plan.plan_id,
            approved_plan.source,
            approved_plan.policy,
            approved_plan.pins,
            replace(approval, song_passages=(first, damaged_last)),
        )


def test_a_reopened_passage_plan_rejects_a_pin_outside_its_internal_cuts(
    approved_plan: PassagePlan,
) -> None:
    approval = approved_plan.approval
    with pytest.raises(ValueError, match="Pinned boundaries"):
        PassagePlan.reconstitute(
            approved_plan.plan_id,
            approved_plan.source,
            approved_plan.policy,
            frozenset({21}),
            approval,
        )


def test_a_reopened_passage_plan_checks_the_ending_facts_against_its_policy(
    approved_plan: PassagePlan,
) -> None:
    approval = approved_plan.approval
    with pytest.raises(ValueError, match="permitted ending"):
        PassagePlan.reconstitute(
            approved_plan.plan_id,
            approved_plan.source,
            SongBoundaryPolicy(PermittedEnding.SENTENCE),
            approved_plan.pins,
            approval,
        )


@pytest.mark.parametrize("change", [-1, 1])
def test_a_reopened_plan_requires_mapped_words_for_its_exact_source_extent(
    approved_plan: PassagePlan, change: int
) -> None:
    approval = approved_plan.approval
    words = approval.scripture.words
    changed_words = words[:-1] if change < 0 else (*words, words[-1])
    changed = replace(
        approval, scripture=replace(approval.scripture, words=changed_words)
    )
    with pytest.raises(ValueError, match="Mapped words must cover the source passage"):
        PassagePlan.reconstitute(
            approved_plan.plan_id,
            approved_plan.source,
            approved_plan.policy,
            approved_plan.pins,
            changed,
        )


@pytest.mark.parametrize(
    ("ending", "verse_end"),
    [(WordEnding.SEMICOLON, False), (WordEnding.SENTENCE, True)],
)
def test_a_reopened_plan_rejects_ending_facts_that_disagree_with_its_words(
    approved_plan: PassagePlan, ending: WordEnding, verse_end: bool
) -> None:
    approval = approved_plan.approval
    first, last = approval.song_passages
    changed = replace(
        approval,
        song_passages=(replace(first, ending=ending, verse_end=verse_end), last),
    )
    with pytest.raises(ValueError, match="ending must match the mapped Scripture"):
        PassagePlan.reconstitute(
            approved_plan.plan_id,
            approved_plan.source,
            approved_plan.policy,
            approved_plan.pins,
            changed,
        )


def test_a_reopened_plan_rejects_a_false_verse_end_inside_a_verse(
    edition: BibleEdition,
) -> None:
    plan = PassagePlan.create(
        edition,
        ScriptureRange(edition.id, 8, 21),
        "1:3–4",
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
        cuts=frozenset({12}),
        translation="Synthetic translation",
        pasted_text="3 then the bells rang. The choir waited; everyone listened. 4 Dr. Vale called, “Ready?”",
    )
    approval = plan.approval
    first, last = approval.song_passages
    changed = replace(approval, song_passages=(replace(first, verse_end=True), last))
    with pytest.raises(ValueError, match="ending must match the mapped Scripture"):
        PassagePlan.reconstitute(
            plan.plan_id, plan.source, plan.policy, plan.pins, changed
        )


def test_an_approved_plan_keeps_ending_facts_for_a_source_starting_at_a_later_verse(
    edition: BibleEdition,
) -> None:
    plan = PassagePlan.create(
        edition,
        ScriptureRange(edition.id, 5, 17),
        "1:2–3",
        SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
        pins=frozenset({8}),
        translation="Synthetic translation",
        pasted_text="2 beside the river; 3 then the bells rang. The choir waited; everyone listened.",
    )
    assert plan.approval.scripture.words[0].text == "beside"
    assert [song.ending for song in plan.approval.song_passages] == [
        WordEnding.SEMICOLON,
        WordEnding.SENTENCE,
    ]


@pytest.mark.parametrize(
    ("proposals", "expected"),
    [(frozenset({8, 12}), {12}), (frozenset({8, 12, 18}), {12, 18})],
)
def test_preview_keeps_all_proposed_cuts_distinct_from_the_pin_even_on_conflict(
    edition: BibleEdition, proposals: frozenset[int], expected: set[int]
) -> None:
    preview = preview_source_passage(
        edition,
        ScriptureRange(edition.id, 0, 21),
        SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
        pins=frozenset({8}),
        cuts=proposals,
    )
    assert preview.pins == {8}
    assert preview.cuts == expected
