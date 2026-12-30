from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from bible_music.storage_adapter.sqlite import connect, write_transaction
from bible_music.storage_adapter.wavpack import WavPackCodec

from .conftest import REPEATED_WAV, TERMINAL_WAV
from .passages_scenario import PassagesScenario
from .qt_passages_driver import QtPassagesDriver

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


@pytest.fixture
def producer_browsing_passages(
    review_database: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[PassagesScenario]:
    driver = QtPassagesDriver(review_database, qt_wait, monkeypatch)
    try:
        yield driver
    finally:
        driver.close()


def test_producer_opens_existing_takes_from_passages(
    producer_browsing_passages: PassagesScenario, registered_choruses: None
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.expect_passages_home()
    producer.open_existing_takes()
    producer.expect_takes("repeated-chorus", "terminal-chorus")


def test_producer_sees_the_saved_recording_overage_and_auditions_a_take(
    producer_browsing_passages: PassagesScenario, registered_choruses: None
) -> None:
    codec = WavPackCodec()
    repeated_wav = REPEATED_WAV.read_bytes()
    used_bytes = len(codec.encode(repeated_wav)) + len(
        codec.encode(TERMINAL_WAV.read_bytes())
    )
    limit_bytes = used_bytes - 1

    producer = producer_browsing_passages
    producer.open_workspace()
    producer.set_recording_limit(limit_bytes)
    producer.expect_recording_usage(used_bytes, limit_bytes, overage_bytes=1)

    producer.restart()
    producer.expect_recording_usage(used_bytes, limit_bytes, overage_bytes=1)
    producer.open_existing_takes()
    producer.expect_takes("repeated-chorus", "terminal-chorus")
    producer.open_registered_take("repeated-chorus")
    producer.audition_open_take(repeated_wav)


@pytest.fixture
def saved_passage_with_keeper(review_database: Path, registered_choruses: None) -> None:
    with connect(review_database) as connection, write_transaction(connection):
        connection.executescript("""
            INSERT INTO passage_plans (
                plan_id, plan_revision, edition, source_reference, source_start,
                source_stop, permitted_ending, require_verse_end, translation,
                source_text, source_words
            ) VALUES ('synthetic-plan', '1', 'synthetic-edition-1', 'Example 1:1–2',
                      10, 19, 'ANY_WORD', 0, 'Synthetic translation',
                      '1 We sing with joy give thanks. 2 Begin again today.',
                      '[ ["We", "Example 1:1", "OTHER", false],
                         ["sing", "Example 1:1", "OTHER", false],
                         ["with", "Example 1:1", "OTHER", false],
                         ["joy", "Example 1:1", "OTHER", false],
                         ["give", "Example 1:1", "OTHER", false],
                         ["thanks.", "Example 1:1", "SENTENCE", true],
                         ["Begin", "Example 1:2", "OTHER", false],
                         ["again", "Example 1:2", "OTHER", false],
                         ["today.", "Example 1:2", "SENTENCE", true] ]');
            INSERT INTO planned_song_passages (
                plan_id, plan_revision, source_start, source_stop, ending,
                verse_end, pinned
            ) VALUES ('synthetic-plan', '1', 10, 16, 'SENTENCE', 1, 1),
                     ('synthetic-plan', '1', 16, 19, 'SENTENCE', 1, 0);
            INSERT INTO arrangement_revisions
            SELECT 'older-plan-arrangement', revision, plan_id, 'prior', edition,
                   source_start, source_stop, scripture_words,
                   structure_authority, structure_direction, genre_authority, genre_direction,
                   prompt_authority, prompt_direction, latitude, refrain, structure, genre, prompt
            FROM arrangement_revisions WHERE arrangement_id = 'terminal-chorus';
            INSERT INTO arrangement_placements
            SELECT 'older-plan-arrangement', arrangement_revision, position, section,
                   voice, source_start, source_stop, origin, echo_of, overlaps_with
            FROM arrangement_placements WHERE arrangement_id = 'terminal-chorus';
            INSERT INTO registered_takes (take_id, audio_revision, arrangement_id, arrangement_revision)
            VALUES ('take-from-older-plan', 'original', 'older-plan-arrangement', '1');
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            SELECT 'take-from-older-plan', revision, sha256, payload
            FROM take_audio_revisions WHERE take_id = 'terminal-chorus';
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            SELECT 'repeated-chorus', 'repaired', sha256, payload
            FROM take_audio_revisions WHERE take_id = 'terminal-chorus';
            INSERT INTO take_audio_repairs (take_id, revision, parent_revision, duration_ms, join_cues_ms)
            VALUES ('repeated-chorus', 'repaired', 'original', 2500, '[]');
            INSERT INTO producer_rubrics VALUES ('Learn the words', '1', 'Clear words');
            INSERT INTO rubric_reviews (
                review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
                rubric_name, rubric_revision, eligible, score, reason, created_at
            ) VALUES ('chosen-review', 'repeated-chorus', 'repaired', 'repeated-chorus',
                      '1', 'Learn the words', '1', 1, 80, 'Clear words',
                      '2025-01-01T00:00:00.000000+00:00');
            INSERT INTO saved_finalist_lists (
                list_id, plan_id, plan_revision, edition, source_start, source_stop,
                rubric_name, rubric_revision, keeper_review_id
            ) VALUES ('shortlist', 'synthetic-plan', '1', 'synthetic-edition-1', 10, 16,
                      'Learn the words', '1', 'chosen-review');
            INSERT INTO saved_finalists VALUES ('shortlist', 0, 'chosen-review');
            """)


def test_producer_reopens_a_source_passage_and_auditions_the_saved_keeper(
    producer_browsing_passages: PassagesScenario,
    saved_passage_with_keeper: None,
    tmp_path: Path,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.expect_saved_passage("Example 1:1–2", "Keepers selected · 1 of 2")
    producer.restart()
    producer.open_source_passage("Example 1:1–2")
    producer.open_song_passage(1)
    producer.expect_takes("repeated-chorus", "terminal-chorus")
    repaired_wav = TERMINAL_WAV.read_bytes()
    producer.audition_keeper("repeated-chorus", "repaired", 80, repaired_wav)
    keeper = tmp_path / "keeper.wav"
    producer.export_keeper(keeper)
    assert keeper.read_bytes() == repaired_wav


@pytest.fixture
def song_passage_ready_for_cleanup(
    review_database: Path, saved_passage_with_keeper: None
) -> None:
    with connect(review_database) as connection, write_transaction(connection):
        connection.executescript("""
            INSERT INTO registered_takes
            VALUES ('higher-ranked-take', 'original', 'terminal-chorus', '1');
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            SELECT 'higher-ranked-take', 'original', sha256, payload
            FROM take_audio_revisions WHERE take_id = 'repeated-chorus' AND revision = 'original';
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            SELECT 'terminal-chorus', 'finalist-repair', sha256, payload
            FROM take_audio_revisions WHERE take_id = 'repeated-chorus' AND revision = 'original';
            INSERT INTO take_audio_repairs (take_id, revision, parent_revision, duration_ms, join_cues_ms)
            VALUES ('terminal-chorus', 'finalist-repair', 'original', 2850, '[1000]');
            INSERT INTO rubric_reviews (
                review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
                rubric_name, rubric_revision, eligible, score, reason, created_at
            ) VALUES
                ('other-finalist-review', 'terminal-chorus', 'finalist-repair', 'terminal-chorus',
                 '1', 'Learn the words', '1', 1, 75, 'Clear performance',
                 '2025-01-01T00:00:00.000000+00:00'),
                ('newer-review', 'higher-ranked-take', 'original', 'terminal-chorus',
                 '1', 'Learn the words', '1', 1, 99, 'Very easy to sing',
                 '2025-02-01T00:00:00.000000+00:00'),
                ('past-keeper-review', 'repeated-chorus', 'original', 'repeated-chorus',
                 '1', 'Learn the words', '1', 1, 82, 'Earlier keeper',
                 '2024-12-01T00:00:00.000000+00:00');
            INSERT INTO saved_finalists VALUES ('shortlist', 1, 'other-finalist-review');
            INSERT INTO saved_finalist_lists (
                position, list_id, plan_id, plan_revision, edition, source_start, source_stop,
                rubric_name, rubric_revision, keeper_review_id
            ) VALUES (0, 'earlier-shortlist', 'synthetic-plan', '1', 'synthetic-edition-1', 10, 16,
                      'Learn the words', '1', 'past-keeper-review');
            INSERT INTO saved_finalists VALUES ('earlier-shortlist', 0, 'past-keeper-review');
            """)


def test_producer_keeps_the_saved_finalists_then_switches_keepers_after_reopening(
    producer_browsing_passages: PassagesScenario,
    song_passage_ready_for_cleanup: None,
    repeated_chorus_wav: bytes,
    tmp_path: Path,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.open_source_passage("Example 1:1–2")
    producer.open_song_passage(1)
    producer.open_registered_take("higher-ranked-take")
    producer.open_keeper_selection()
    preview = producer.clean_up_song_passage(
        "Keep the saved finalists’ takes", confirm=True
    )
    assert "Takes · 1" in preview
    assert "higher-ranked-take" in preview
    assert "Rubric review · newer-review" in preview
    assert "Saved finalist lists · 0" in preview
    removed_bytes = len(WavPackCodec().encode(repeated_chorus_wav))
    assert f"Estimated reusable recording space · {removed_bytes:,} bytes" in preview
    producer.expect_takes("repeated-chorus", "terminal-chorus")

    producer.restart()
    producer.expect_saved_passage("Example 1:1–2", "Keepers selected · 1 of 2")
    producer.open_source_passage("Example 1:1–2")
    producer.open_song_passage(1)
    producer.expect_takes("repeated-chorus", "terminal-chorus")
    producer.open_registered_take("terminal-chorus")
    producer.audition_open_take(TERMINAL_WAV.read_bytes())
    producer.audition_keeper(
        "repeated-chorus", "repaired", 80, TERMINAL_WAV.read_bytes()
    )
    producer.audition_finalist(2, repeated_chorus_wav)
    producer.choose_finalist_as_keeper()
    destination = tmp_path / "new-keeper.wav"
    producer.export_keeper(destination)
    assert destination.read_bytes() == repeated_chorus_wav


def test_producer_keeps_only_the_keeper_take_and_exports_the_same_repair(
    producer_browsing_passages: PassagesScenario,
    song_passage_ready_for_cleanup: None,
    repeated_chorus_wav: bytes,
    tmp_path: Path,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.open_source_passage("Example 1:1–2")
    producer.open_song_passage(1)
    producer.open_registered_take("repeated-chorus")
    producer.open_keeper_selection()
    preview = producer.clean_up_song_passage("Keep the keeper’s take", confirm=False)
    assert "Keeper retained · repeated-chorus · repaired" in preview
    assert (
        "The saved shortlist will be replaced with a list containing only the keeper."
        in preview
    )
    assert "Takes · 2" in preview
    assert "Audio revisions · 3" in preview
    assert "Saved finalist lists · 1" in preview
    producer.expect_takes("higher-ranked-take", "repeated-chorus", "terminal-chorus")

    producer.clean_up_song_passage("Keep the keeper’s take", confirm=True)
    producer.restart()
    producer.expect_saved_passage("Example 1:1–2", "Keepers selected · 1 of 2")
    producer.open_source_passage("Example 1:1–2")
    producer.open_song_passage(1)
    producer.expect_takes("repeated-chorus")
    producer.open_registered_take("repeated-chorus")
    producer.audition_open_take(repeated_chorus_wav)
    repaired_wav = TERMINAL_WAV.read_bytes()
    producer.audition_keeper("repeated-chorus", "repaired", 80, repaired_wav)
    destination = tmp_path / "keeper.wav"
    producer.export_keeper(destination)
    assert destination.read_bytes() == repaired_wav


@pytest.fixture
def takes_with_a_shared_arrangement(
    review_database: Path, saved_passage_with_keeper: None, saved_omission: str
) -> None:
    with connect(review_database) as connection, write_transaction(connection):
        connection.executescript("""
            INSERT INTO registered_takes VALUES ('another-chorus', 'original', 'repeated-chorus', '1');
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            SELECT 'another-chorus', revision, sha256, payload
            FROM take_audio_revisions WHERE take_id = 'repeated-chorus' AND revision = 'original';
            """)


def test_producer_deletes_a_repaired_take_and_can_still_audition_another_take(
    producer_browsing_passages: PassagesScenario,
    takes_with_a_shared_arrangement: None,
    repeated_chorus_wav: bytes,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.open_source_passage("Example 1:1–2")
    producer.open_song_passage(1)
    producer.open_registered_take("repeated-chorus")
    preview = producer.delete_open_take(confirm=False)
    assert "Delete take repeated-chorus?" in preview
    assert "Audio revisions · 2" in preview
    assert "Reviews · 2" in preview
    assert "Saved finalist lists · 1" in preview
    assert "Arrangements kept · 1" in preview
    codec = WavPackCodec()
    recording_bytes = len(codec.encode(repeated_chorus_wav)) + len(
        codec.encode(TERMINAL_WAV.read_bytes())
    )
    assert f"{recording_bytes:,} bytes" in preview
    producer.audition_open_take(repeated_chorus_wav)

    producer.delete_open_take(confirm=True)
    producer.expect_takes("another-chorus", "terminal-chorus")
    producer.restart()
    producer.expect_saved_passage("Example 1:1–2", "Keepers selected · 0 of 2")
    producer.open_source_passage("Example 1:1–2")
    producer.open_song_passage(1)
    producer.expect_takes("another-chorus", "terminal-chorus")
    producer.open_registered_take("another-chorus")
    producer.audition_open_take(repeated_chorus_wav)


def test_producer_deletes_a_saved_passage_plan_and_auditions_a_take_from_another_revision(
    producer_browsing_passages: PassagesScenario, saved_passage_with_keeper: None
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.set_recording_limit(1_000_000)
    producer.open_source_passage("Example 1:1–2")
    preview = producer.delete_source_passage()
    assert "Delete passage plan for Example 1:1–2?" in preview
    assert "Takes · 2" in preview
    assert "Audio revisions · 3" in preview
    assert "Arrangements removed · 2" in preview
    assert "Saved finalist lists · 1" in preview
    producer.expect_passages_home()
    producer.expect_no_saved_passage("Example 1:1–2")
    survivor = TERMINAL_WAV.read_bytes()
    producer.expect_recording_usage(len(WavPackCodec().encode(survivor)), 1_000_000)

    producer.restart()
    producer.expect_no_saved_passage("Example 1:1–2")
    producer.open_existing_takes()
    producer.expect_takes("take-from-older-plan")
    producer.open_registered_take("take-from-older-plan")
    producer.audition_open_take(survivor)


def approve_one_verse(producer: PassagesScenario) -> None:
    producer.start_passage("Studio edition 2026", "Titus 1:1", "1 Begin again today.")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.preview_arrangement()
    producer.approve_arrangement()


def test_plan_deletion_requires_a_fresh_preview_when_a_take_arrives(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    producer.use_local_voice(TERMINAL_WAV.read_bytes())
    producer.open_workspace()
    approve_one_verse(producer)

    with producer.another_session() as editor:
        editor.set_recording_limit(1)
        editor.open_source_passage("Titus 1:1")
        preview = editor.delete_source_passage(
            before_confirmation=producer.generate_spoken_take
        )
        assert "Takes · 0" in preview
        editor.expect_deletion_blocked("Review the updated deletion preview")
        size = len(WavPackCodec().encode(TERMINAL_WAV.read_bytes()))
        editor.expect_recording_usage(size, 1, size - 1)
        assert "Takes · 1" in editor.delete_source_passage()
        editor.expect_no_saved_passage("Titus 1:1")

    producer.expect_generation_refused(
        "The latest approved arrangement is no longer available."
    )


def test_producer_corrects_and_saves_a_plan_for_a_whole_pasted_passage(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.start_passage(
        "Studio edition 2026",
        "Titus 1:15–2:2",
        "15 At dawn the singers gathered\n1 then the bells rang. 2 The choir waited.",
    )
    producer.preview_passage()
    producer.expect_passage_error("Expected verse Titus 1:16")
    producer.paste_source_passage(
        "15 At dawn the singers gathered 16 beside the river;\n"
        "1 then the bells rang. 2 The choir waited."
    )
    producer.allow_semicolons()
    producer.preview_passage()
    producer.expect_passage_preview("Titus 1:15–2:2 · 4 verses")
    producer.expect_passage_preview("Titus 1:16  beside the river;")
    producer.pin_cut_after("river;")
    producer.preview_passage()
    producer.save_passage()

    producer.restart()
    producer.expect_saved_passage("Titus 1:15–2:2 · Studio edition 2026", "0 of 2")
    producer.open_source_passage("Titus 1:15–2:2")
    producer.expect_song_passage(
        1, "Titus 1:15–16", "At dawn the singers gathered beside the river;"
    )
    producer.expect_song_passage(
        2, "Titus 2:1–2", "then the bells rang. The choir waited."
    )


WARNING = (
    "He heard the sound of many feet upon the road beyond the hill and called "
    "to those who watched the eastern gate to light their lamps and wake the "
    "sleepers in the houses by the river before the travelers reached the bridge "
    "where the children of the village had gathered to wait for the morning."
)
WELCOME = (
    "When the travelers came into view the children saw their brothers walking "
    "at the head of the company and ran to meet them with songs of welcome "
    "while their mothers brought bread and water from the houses and set a "
    "table in the shade of the trees beside the road for everyone who was weary."
)


def test_producer_pins_one_cut_delegates_the_rest_and_arranges_a_saved_song(
    producer_browsing_passages: PassagesScenario,
) -> None:
    opening = "The watchman listened."
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.start_passage(
        "Studio edition", "Titus 1:1–3", f"1 {opening} 2 {WARNING} 3 {WELCOME}"
    )
    producer.preview_passage()
    producer.pin_cut_after("listened.")
    producer.ask_artist_to_propose_cuts()
    producer.expect_planned_song(1, "Titus 1:1", "Producer pinned", opening)
    producer.expect_planned_song(2, "Titus 1:2", "Artist proposed", WARNING)
    producer.expect_planned_song(3, "Titus 1:3", "Source endpoint", WELCOME)
    producer.save_passage()

    producer.restart()
    producer.open_source_passage("Titus 1:1–3")
    producer.expect_song_passage(1, "Titus 1:1", opening)
    producer.expect_song_passage(2, "Titus 1:2", WARNING)
    producer.expect_song_passage(3, "Titus 1:3", WELCOME)
    producer.arrange_song_passage(2)
    producer.fix_structure("Verse only")
    producer.preview_arrangement()
    producer.expect_verse_only(WARNING)
    producer.approve_arrangement()


def test_producer_can_remove_or_pin_a_suggestion_inside_a_verse(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    whole_verse = f"{WARNING} {WELCOME}"
    producer.start_passage("Studio edition", "Titus 1:1", f"1 {whole_verse}")
    producer.preview_passage()
    producer.expect_planned_song(1, "Titus 1:1", "Source endpoint", whole_verse)

    producer.ask_artist_to_propose_cuts()
    producer.expect_planned_song(
        1, "Titus 1:1 (words 1–55)", "Artist proposed", WARNING
    )
    producer.expect_planned_song(
        2, "Titus 1:1 (words 56–110)", "Source endpoint", WELCOME
    )
    producer.remove_cut_after("morning.")
    producer.expect_passage_error("Preview the plan")
    producer.preview_passage()
    producer.expect_planned_song(1, "Titus 1:1", "Source endpoint", whole_verse)

    producer.ask_artist_to_propose_cuts()
    producer.pin_cut_after("morning.")
    producer.ask_artist_to_propose_cuts()
    producer.expect_planned_song(
        1, "Titus 1:1 (words 1–55)", "Producer pinned", WARNING
    )
    producer.save_passage()
    producer.expect_song_passage(2, "Titus 1:1 (words 56–110)", WELCOME)


def test_producer_previews_a_reference_and_the_supplied_source_endpoint(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.start_passage(
        "Studio edition 2026", "Titus 4", "1 At dawn the singers gathered"
    )
    producer.preview_passage()
    producer.expect_passage_error("was not found")
    producer.restart()
    producer.start_passage(
        "Studio edition 2026", "Titus 1:1", "1 At dawn the singers gathered"
    )
    producer.preview_passage()
    producer.expect_passage_error("Source endpoint")
    producer.allow_any_word()
    producer.preview_passage()
    producer.save_passage()
    producer.restart()
    producer.expect_saved_passage("Titus 1:1", "Keepers selected · 0 of 1")


def test_producer_uses_a_suggested_partial_verse_endpoint_and_reopens_the_plan(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.start_passage(
        "Studio edition 2026", "Titus 1:1–2", "1 Sing. Then wait,\n2 and listen,"
    )
    producer.preview_passage()
    producer.expect_passage_error("Source endpoint conflicts")
    producer.end_source_after("Sing.")
    producer.expect_passage_preview("Titus 1:1a · 1 verse")
    producer.save_passage()

    producer.restart()
    producer.expect_saved_passage("Titus 1:1a · Studio edition 2026", "0 of 1")
    producer.open_source_passage("Titus 1:1a")
    producer.expect_song_passage(1, "Titus 1:1 (words 1–1)", "Sing.")


def test_producer_selects_the_last_word_of_a_requested_partial_verse(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.start_passage(
        "Studio edition 2026",
        "Titus 1:1-3a",
        "1 We sing. 2 We listen. 3 Everyone will sing.",
    )
    producer.allow_any_word()
    producer.preview_passage()
    producer.expect_passage_error("Choose the last word of the source passage")
    producer.end_source_after("will")
    producer.expect_passage_preview("Titus 1:1–3a · 3 verses")
    producer.save_passage()

    producer.expect_song_passage(
        1, "Titus 1:1–3 word 2", "We sing. We listen. Everyone will"
    )


def test_producer_approves_a_single_terminal_chorus_for_one_song_passage(
    producer_browsing_passages: PassagesScenario, saved_passage_with_keeper: None
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.open_source_passage("Example 1:1–2")
    producer.arrange_song_passage(2)
    producer.fix_structure("Single terminal chorus")
    producer.fix_genre("Acoustic folk")
    producer.delegate_prompt()
    producer.preview_arrangement()
    producer.expect_terminal_chorus("Acoustic folk", "Begin again", "today.")
    producer.approve_arrangement()
    producer.restart()
    producer.open_source_passage("Example 1:1–2")
    producer.arrange_song_passage(2)
    producer.expect_terminal_chorus("Acoustic folk", "Begin again", "today.")


def test_producer_shares_a_refrain_but_fixes_different_prompts_for_two_songs(
    producer_browsing_passages: PassagesScenario, saved_passage_with_keeper: None
) -> None:
    producer = producer_browsing_passages
    producer.open_workspace()
    producer.open_source_passage("Example 1:1–2")
    refrain = "Remember the song!"
    songs = (
        (1, "We sing with joy give thanks.", "  Piano alone.\nBuild gently.  "),
        (2, "Begin again today.", "  Close harmony.\nFinish quietly.  "),
    )
    for number, scripture, prompt in songs:
        producer.arrange_song_passage(number)
        producer.fix_structure("Shared custom refrain")
        producer.authorize_refrain(refrain)
        producer.fix_prompt(prompt)
        producer.preview_arrangement()
        producer.expect_shared_refrain(scripture, refrain, prompt)
        producer.approve_arrangement()
        producer.back_to_song_passages()

    producer.restart()
    producer.open_source_passage("Example 1:1–2")
    for number, scripture, prompt in songs:
        producer.arrange_song_passage(number)
        producer.expect_shared_refrain(scripture, refrain, prompt)
        producer.back_to_song_passages()


def test_producer_generates_and_reopens_a_spoken_take_with_a_repeated_chorus(
    producer_browsing_passages: PassagesScenario, saved_passage_with_keeper: None
) -> None:
    producer = producer_browsing_passages
    recording = REPEATED_WAV.read_bytes()
    producer.use_local_voice(recording)
    producer.open_workspace()
    producer.open_source_passage("Example 1:1–2")
    producer.arrange_song_passage(2)
    producer.fix_structure("Repeated Scripture chorus")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.allow_attempts_per_song(2)
    producer.expect_offline_offer(remaining=2)
    take = producer.generate_spoken_take()
    producer.expect_spoken_words("Begin", "again today.", "Begin")
    producer.expect_offline_offer(remaining=1)

    producer.restart()
    producer.open_source_passage("Example 1:1–2")
    producer.arrange_song_passage(2)
    producer.expect_offline_offer(remaining=1)
    producer.back_to_song_passages()
    producer.open_song_passage(2)
    producer.open_registered_take(take)
    producer.audition_open_take(recording)


def test_recording_limit_refuses_new_speech_until_the_producer_raises_it(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    recording = TERMINAL_WAV.read_bytes()
    size = len(WavPackCodec().encode(recording))
    producer.use_local_voice(recording)
    producer.open_workspace()
    producer.set_recording_limit(0)
    approve_one_verse(producer)
    producer.allow_attempts_per_song(2)
    producer.expect_generation_refused("Workspace recording limit reached.")
    producer.expect_offline_offer(remaining=2)
    producer.set_recording_limit(1)
    producer.generate_spoken_take()
    producer.expect_spoken_words("Begin again today.")
    producer.expect_recording_usage(size, 1, size - 1)
    producer.expect_generation_refused("Workspace recording limit reached.")
    producer.expect_offline_offer(remaining=1)
    producer.set_recording_limit(size + 1)
    producer.generate_spoken_take()
    producer.expect_recording_usage(2 * size, size + 1, size - 1)
    producer.expect_offline_offer(remaining=0)


def test_a_later_approval_cannot_change_a_performance_already_requested(
    producer_browsing_passages: PassagesScenario, saved_passage_with_keeper: None
) -> None:
    producer = producer_browsing_passages
    prompt = "  Doucement — très calme.\nKeep\u00a0the pulse.  "
    producer.use_local_voice(REPEATED_WAV.read_bytes())
    producer.listener_hears("Begin again today Begin")
    producer.open_workspace()
    producer.open_source_passage("Example 1:1–2")
    producer.arrange_song_passage(2)
    producer.fix_structure("Repeated Scripture chorus")
    producer.fix_prompt(prompt)
    producer.preview_arrangement()
    producer.approve_arrangement()

    producer.review_generated_recordings_automatically()
    with producer.while_generating_spoken_take() as editor:
        editor.open_source_passage("Example 1:1–2")
        editor.arrange_song_passage(2)
        editor.fix_structure("Single terminal chorus")
        editor.fix_genre("Folk")
        editor.fix_prompt("Change the tempo.")
        editor.preview_arrangement()
        editor.approve_arrangement()

    take = producer.wait_for_saved_take()
    producer.expect_spoken_words("Begin", "again today.", "Begin")
    producer.expect_automatic_review_saved()
    producer.restart()
    producer.open_source_passage("Example 1:1–2")
    producer.arrange_song_passage(2)
    producer.expect_terminal_chorus("Folk", "Begin again", "today.")
    producer.back_to_song_passages()
    producer.open_song_passage(2)
    producer.open_registered_take(take)
    producer.expect_spoken_request(prompt, "Begin\nagain today.\nBegin")
    producer.expect_saved_matching_review()
    producer.review_and_expect_match()
    producer.expect_listens(2)


def test_producer_gets_two_distinct_takes_for_one_request_even_with_identical_audio(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    recording = TERMINAL_WAV.read_bytes()
    producer.offer_pair(recording, recording)
    producer.open_workspace()
    approve_one_verse(producer)
    producer.allow_attempts_per_song(3)
    producer.expect_offline_offer(remaining=3, performances=2)
    first, second = producer.generate_pair()
    assert first != second
    producer.expect_offline_offer(remaining=1, performances=2)

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.open_song_passage(1)
    producer.expect_takes(first, second)
    producer.open_registered_take(second)
    producer.audition_open_take(recording)


def test_producer_recovers_the_second_recording_without_spending_another_attempt(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    second_audio = REPEATED_WAV.read_bytes()
    first_audio = TERMINAL_WAV.read_bytes()
    used = len(WavPackCodec().encode(first_audio)) + len(
        WavPackCodec().encode(second_audio)
    )
    producer.interrupt_second_download(first_audio, second_audio)
    producer.open_workspace()
    producer.set_recording_limit(1)
    approve_one_verse(producer)
    producer.allow_attempts_per_song(2)
    first = producer.generate_first_of_pair()

    producer.reopen_without_disk_space()
    producer.open_source_passage("Titus 1:1")
    producer.expect_deletion_preview_blocked("outstanding generation")
    producer.arrange_song_passage(1)
    producer.resume_generation()
    producer.expect_generation_status("Free disk space")
    producer.expect_generation_status("Resume generation")
    producer.expect_generation_progress(
        "1 of 2 recordings saved", "1 recording to retrieve", "$0.00 settled"
    )

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_offline_offer(remaining=0, performances=2)
    producer.expect_generation_progress("1 recording to retrieve", "$0.00 settled")
    original, recovered = producer.resume_pair()
    assert original == first
    producer.expect_recording_usage(used, 1, used - 1)
    producer.expect_offline_offer(remaining=0, performances=2)
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.expect_takes(first, recovered)
    producer.open_registered_take(recovered)
    producer.audition_open_take(second_audio)


def test_producer_can_audition_and_review_with_an_unconfirmed_charge(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    audio = REPEATED_WAV.read_bytes()
    producer.delay_acceptance_and_billing(audio)
    producer.listener_hears("Begin again today")
    producer.open_workspace()
    producer.start_passage("Studio edition 2026", "Titus 1:1", "1 Begin again today.")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.fix_prompt("The original direction.")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.allow_attempts_per_song(1)
    with producer.another_session() as editor:
        editor.open_source_passage("Titus 1:1")
        editor.delete_source_passage(before_confirmation=producer.request_performance)
        editor.expect_deletion_blocked("Song passage 1")
        editor.expect_deletion_blocked("Resume generation")
    producer.expect_generation_progress("Acceptance unknown", "$0.00 reserved")

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_offline_offer(remaining=0)
    producer.fix_prompt("A different direction.")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.resume_generation()
    producer.expect_generation_progress("$0.00 calculated", "Awaiting results")

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.resume_generation()
    take = producer.wait_for_saved_take()
    producer.expect_generation_progress("$0.00 calculated", "1 of 1 recording saved")
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.open_registered_take(take)
    producer.expect_spoken_request("The original direction.", "Begin again today.")
    producer.audition_open_take(audio)
    producer.review_and_expect_match()

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_generation_progress("$0.00 calculated", "1 of 1 recording saved")
    producer.expect_generation_finished()
    producer.expect_offline_offer(remaining=0)
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.expect_takes(take)
    producer.open_registered_take(take)
    producer.expect_saved_matching_review()


def test_a_delegated_spoken_performance_uses_the_objectives_review_choice(
    producer_browsing_passages: PassagesScenario,
) -> None:
    producer = producer_browsing_passages
    producer.use_local_voice(REPEATED_WAV.read_bytes())
    producer.listener_hears("Begin again today")
    producer.open_workspace()
    approve_one_verse(producer)
    producer.save_production_objective(1, automatic_review=True)
    producer.expect_batch("1 remaining", "$0.00 maximum")
    producer.delegate_batch()
    producer.expect_batch("1 commissioned", "Batch complete", enabled=False)
    producer.expect_spoken_words("Begin again today.")
    producer.expect_automatic_review_saved()
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.open_registered_take(producer.wait_for_only_take())
    producer.expect_saved_matching_review()
    producer.expect_listens(1)
