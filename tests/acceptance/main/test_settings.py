from collections.abc import Callable, Iterator
from pathlib import Path
from secrets import token_hex

import pytest

from .conftest import REPEATED_WAV
from .passages_scenario import PassagesScenario
from .qt_passages_driver import QtPassagesDriver

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


class LocalKeychain:
    def __init__(self) -> None:
        self.keys: dict[tuple[str, str], str] = {}
        self.locked = False
        self.reads = 0

    def get_password(self, service: str, username: str) -> str | None:
        self.reads += 1
        if self.locked:
            raise RuntimeError("Locked")
        return self.keys.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.keys[service, username] = password

    def delete_password(self, service: str, username: str) -> None:
        del self.keys[service, username]


@pytest.fixture(autouse=True)
def local_keys(monkeypatch: pytest.MonkeyPatch) -> LocalKeychain:
    keys = LocalKeychain()
    monkeypatch.setattr("bible_music.main.desktop.system_keyring", lambda: keys)
    return keys


@pytest.fixture
def workspaces(
    review_database: Path,
    tmp_path: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[PassagesScenario, PassagesScenario]]:
    first = QtPassagesDriver(review_database, qt_wait, monkeypatch)
    second = QtPassagesDriver(tmp_path / "other.sqlite", qt_wait, monkeypatch)
    try:
        yield first, second
    finally:
        second.close()
        first.close()


def test_each_workspace_remembers_its_own_generator(
    workspaces: tuple[PassagesScenario, PassagesScenario],
) -> None:
    first, second = workspaces
    first.open_workspace()
    first.expect_preference("macOS speech")
    second.open_workspace()
    second.choose_generator("Mureka · O2")
    second.restart()
    second.expect_preference("Mureka · O2")
    first.restart()
    first.expect_preference("macOS speech")


def test_switching_generator_preserves_an_interrupted_operation_and_a_finished_take(
    workspaces: tuple[PassagesScenario, PassagesScenario],
    local_keys: LocalKeychain,
) -> None:
    producer, _ = workspaces
    local_keys.locked = True
    audio = REPEATED_WAV.read_bytes()
    producer.use_local_voice(audio)
    producer.lose_second_speech_reply()
    producer.open_workspace()
    producer.start_passage("Studio edition 2026", "Titus 1:1", "1 Begin again today.")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.fix_prompt("The original direction.")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.allow_attempts_per_song(3)
    take = producer.generate_spoken_take()
    producer.request_performance()
    producer.expect_generation_progress("Acceptance unknown", "$0.00 reserved")

    producer.restart()
    producer.choose_generator("Mureka · O2")
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_mureka_blocked(remaining=1)
    producer.resume_generation()
    producer.expect_generation_progress("Acceptance unknown", "$0.00 reserved")
    producer.expect_generation_status("Local speech has no job history")
    producer.expect_mureka_blocked(remaining=1)
    producer.expect_spoken_words("Begin again today.")
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.open_registered_take(take)
    producer.expect_spoken_request("The original direction.", "Begin again today.")
    producer.audition_open_take(audio)

    producer.restart()
    producer.choose_generator("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_offline_offer(remaining=1)


def test_a_key_is_shared_even_when_another_workspace_is_closed(
    workspaces: tuple[PassagesScenario, PassagesScenario],
    local_keys: LocalKeychain,
    review_database: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    first, second = workspaces
    original, replacement = token_hex(), token_hex()
    first.open_workspace()
    first.expect_preference("macOS speech")
    second.open_workspace()
    second.choose_generator("Mureka · O2")
    second.expect_key_status("No key")
    second.enter_key(original)
    second.restart()
    second.expect_key_status("Configured locally")
    second.close()
    first.restart()
    first.choose_generator("Mureka · O2")
    first.expect_key_status("Configured locally")
    first.enter_key(replacement, confirm=False)
    first.remove_key(confirm=False)
    assert list(local_keys.keys.values()) == [original]
    first.enter_key(replacement)
    second.open_workspace()
    second.expect_key_status("Configured locally")
    assert list(local_keys.keys.values()) == [replacement]
    second.close()
    first.remove_key()
    second.open_workspace()
    second.expect_key_status("No key")
    local_keys.locked = True
    second.expect_key_status("unavailable")
    second.choose_generator("macOS speech")
    second.restart()
    second.expect_preference("macOS speech")
    for key in (original, replacement):
        assert key not in caplog.text
        for database in (review_database, tmp_path / "other.sqlite"):
            assert key.encode() not in database.read_bytes()


def test_inspect_an_approved_song_offline_with_the_key_store_locked(
    workspaces: tuple[PassagesScenario, PassagesScenario],
    local_keys: LocalKeychain,
) -> None:
    producer, _ = workspaces
    producer.open_workspace()
    producer.choose_generator("Mureka · O2")
    local_keys.locked = True
    reads = local_keys.reads
    producer.restart()
    producer.start_passage("Studio edition 2026", "Titus 1:1", "1 Begin again today.")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Repeated Scripture chorus")
    prompt = "  Muted brass.\nPiano\u00a0solo.  "
    producer.fix_prompt(prompt)
    producer.preview_arrangement()
    producer.approve_arrangement()
    lyrics = "[Chorus]\nBegin\n\n[Verse]\nagain today.\n\n[Chorus]\nBegin"
    producer.expect_prepared_request(lyrics, prompt, "female", 2)
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_prepared_request(lyrics, prompt, "female", 2)
    assert local_keys.reads == reads

    producer.fix_prompt("a" * 1025)
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.expect_request_conflict("prompt", "1025", "1024")
    assert local_keys.reads == reads


def test_authorize_only_the_inspected_pair_within_the_plan_budget(
    workspaces: tuple[PassagesScenario, PassagesScenario],
    local_keys: LocalKeychain,
) -> None:
    producer, _ = workspaces
    producer.offer_pair_offline()
    producer.open_workspace()
    producer.choose_generator("Mureka · O2")
    local_keys.locked = True
    reads = local_keys.reads
    producer.start_passage("Studio edition 2026", "Titus 1:1", "1 Begin again today.")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.fix_prompt("Muted brass")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.allow_attempts_per_song(1)
    producer.set_run_cap_cents(14)
    producer.inspect_pair()
    producer.expect_pair_offer(remaining=1, enabled=False)
    producer.allow_attempts_per_song(5)
    producer.set_run_cap_cents(8)
    producer.expect_pair_offer(remaining=5, enabled=False)
    producer.set_run_cap_cents(14)
    producer.expect_pair_offer(remaining=5, enabled=True)
    producer.request_performance()
    producer.expect_generation_progress("$0.045 settled")
    producer.expect_run_budget("$0.14", "$0.045", "$0.00", "$0.095")
    producer.inspect_pair()
    producer.expect_pair_offer(remaining=3, enabled=True)
    producer.request_performance()
    producer.expect_generation_progress("Acceptance unknown", "$0.09 reserved")

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.inspect_pair()
    producer.expect_pair_offer(remaining=1, enabled=False)
    producer.expect_run_budget("$0.14", "$0.045", "$0.09", "$0.005")
    producer.expect_submitted_pairs(2)
    assert local_keys.reads == reads

    producer.use_local_voice(REPEATED_WAV.read_bytes())
    producer.restart()
    producer.choose_generator("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.generate_spoken_take()
    producer.expect_run_budget("$0.14", "$0.045", "$0.09", "$0.005")
    producer.expect_spoken_words("Begin again today.")
    producer.expect_submitted_pairs(2)
