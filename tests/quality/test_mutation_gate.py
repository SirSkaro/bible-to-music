import json
import tempfile
import tomllib
from collections.abc import Callable, Iterable, Set
from functools import partial
from pathlib import Path
from threading import Barrier
from typing import Protocol

import pytest

from scripts._verification import mutation
from scripts._verification.config import load_verification_settings
from scripts._verification.mutation import score_report as score_mutations

type MutationResult = dict[str, str]

pytestmark = [pytest.mark.nfr, pytest.mark.q4]


class ScoreReport(Protocol):
    def __call__(
        self,
        report: str,
        expected_modules: Set[Path],
        may_have_no_mutants: Set[Path] = frozenset(),
        *,
        minimum_for: Callable[[Path], int] = ...,
    ) -> bool: ...


REVIEW = Path("src/bible_music/domain/take_review.py")
PLAN = Path("src/bible_music/domain/passage_plan.py")
CONFIRMED = {
    "worker_outcome": "normal",
    "test_outcome": "killed",
    "output": "PYTEST_EXIT=1\n",
}
SURVIVOR = {
    "worker_outcome": "normal",
    "test_outcome": "survived",
    "output": "PYTEST_EXIT=0\n",
}
UNTESTED = {**CONFIRMED, "output": "PYTEST_EXIT=5\n"}


@pytest.fixture
def score_report() -> ScoreReport:
    return partial(score_mutations, minimum_for=lambda _: 95)


def session_report(results: Iterable[tuple[Path, MutationResult | None]]) -> str:
    return "\n".join(
        json.dumps(
            [
                {
                    "mutations": [
                        {
                            "module_path": str(module),
                            "start_pos": [1, 0],
                            "operator_name": "sample operator",
                        }
                    ]
                },
                result,
            ]
        )
        for module, result in results
    )


@pytest.mark.parametrize("nonkill", [SURVIVOR, UNTESTED])
def test_gate_counts_a_survivor_or_untested_mutant_in_the_denominator(
    score_report: ScoreReport, nonkill: MutationResult
) -> None:
    at_threshold = session_report([(REVIEW, CONFIRMED)] * 19 + [(REVIEW, nonkill)])
    below_threshold = session_report([(REVIEW, CONFIRMED)] * 18 + [(REVIEW, nonkill)])
    assert score_report(at_threshold, {REVIEW})
    assert not score_report(below_threshold, {REVIEW})


@pytest.mark.parametrize("partial", [None, {**CONFIRMED, "output": "timeout"}])
def test_incomplete_mutation_runs_fail_even_with_enough_confirmed_kills(
    score_report: ScoreReport, partial: MutationResult | None
) -> None:
    report = session_report([(REVIEW, CONFIRMED)] * 30 + [(REVIEW, partial)])
    assert not score_report(report, {REVIEW})


def test_mutation_gate_does_not_average_modules(score_report: ScoreReport) -> None:
    report = session_report(
        [(REVIEW, CONFIRMED)] * 40 + [(PLAN, CONFIRMED), (PLAN, SURVIVOR)]
    )
    assert not score_report(report, {REVIEW, PLAN})


def test_each_module_is_scored_against_its_own_floor(score_report: ScoreReport) -> None:
    report = session_report(
        [(REVIEW, CONFIRMED)] * 9
        + [(REVIEW, SURVIVOR)]
        + [(PLAN, CONFIRMED)] * 19
        + [(PLAN, UNTESTED)]
    )
    assert score_report(
        report, {REVIEW, PLAN}, minimum_for={REVIEW: 90, PLAN: 95}.__getitem__
    )
    assert not score_report(
        report, {REVIEW, PLAN}, minimum_for={REVIEW: 90, PLAN: 96}.__getitem__
    )


def test_a_file_threshold_takes_precedence_over_its_package_and_the_default(
    tmp_path: Path,
) -> None:
    storage_file = Path("src/bible_music/storage_adapter/sqlite.py")
    for module in (REVIEW, PLAN, storage_file):
        path = tmp_path / module
        path.parent.mkdir(parents=True, exist_ok=True)
        (path.parent / "__init__.py").touch()
        path.touch()
    (tmp_path / "pyproject.toml").write_text(
        """\
[tool.bible-music.verification]
minimum-kill-percent = 95

[tool.bible-music.verification.mutation-package-overrides]
domain = 98

[tool.bible-music.verification.mutation-overrides]
"src/bible_music/domain/passage_plan.py" = 97
""",
        encoding="utf-8",
    )

    settings = load_verification_settings(tmp_path)

    assert settings.mutation_floor_for(PLAN) == 97
    assert settings.mutation_floor_for(REVIEW) == 98
    assert settings.mutation_floor_for(storage_file) == 95


def test_gate_requires_results_for_the_selected_module(
    score_report: ScoreReport,
) -> None:
    assert not score_report("", {REVIEW})


def test_a_module_without_mutable_operators_can_have_an_empty_report(
    score_report: ScoreReport,
) -> None:
    wrapper = Path("src/bible_music/app/passage_planning/ports/inbound.py")
    assert score_report("", {wrapper}, {wrapper})
    assert not score_report(session_report([(wrapper, None)]), {wrapper}, {wrapper})


def test_package_mutation_workers_overlap_in_separate_source_copies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    initializer = REVIEW.with_name("__init__.py")
    for module in (REVIEW, initializer):
        path = tmp_path / module
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("original = True\n")
    (tmp_path / "tests/unit/domain").mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.bible-music.verification]\nminimum-kill-percent = 95\n"
    )
    ready = Barrier(2, timeout=5)

    def init_worker(command: list[str], *, cwd: Path, **_: object) -> None:
        if command[1] != "init":
            return
        module = selected_module(cwd)
        assert module in {REVIEW, initializer}
        (cwd / module).write_text("original = False\n")
        ready.wait()
        sibling = initializer if module == REVIEW else REVIEW
        assert (cwd / sibling).read_text() == "original = True\n"

    def selected_module(cwd: Path) -> Path:
        return Path(
            tomllib.loads((cwd / "mutation.toml").read_text())["cosmic-ray"][
                "module-path"
            ]
        )

    def report(_: list[str], *, cwd: Path, **_kwargs: object) -> str:
        return session_report([(selected_module(cwd), CONFIRMED)])

    monkeypatch.setattr(mutation, "ROOT", tmp_path)
    monkeypatch.setattr(mutation.sys, "argv", ["mutation", "domain"])
    monkeypatch.setenv("BIBLE_MUSIC_MUTATION_HISTORY", "off")
    monkeypatch.delenv("BIBLE_MUSIC_MUTATION_REPORT", raising=False)
    monkeypatch.setattr(mutation.os, "process_cpu_count", lambda: 2)
    monkeypatch.setattr(mutation.subprocess, "run", init_worker)
    monkeypatch.setattr(mutation.subprocess, "check_output", report)

    assert mutation.main() == 0
    output = capsys.readouterr().out
    assert f"{initializer}: 1/1 confirmed kills" in output
    assert f"{REVIEW}: 1/1 confirmed kills" in output
    assert (tmp_path / REVIEW).read_text() == "original = True\n"


def test_mutation_history_reruns_the_edited_source_and_reuses_an_unchanged_kill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    workspaces = tmp_path / "workspaces"
    workspaces.mkdir()
    workspace_link = tmp_path / "workspace-link"
    workspace_link.symlink_to(workspaces, target_is_directory=True)
    monkeypatch.setattr(tempfile, "tempdir", str(workspace_link))
    source = tmp_path / REVIEW
    source.parent.mkdir(parents=True)
    source.with_name("__init__.py").touch()
    source.parent.parent.joinpath("__init__.py").touch()
    source.write_text(
        'def answer() -> tuple[str, bool]:\n    return "first", True\n\n'
        "def unused() -> bool:\n    return True\n",
        encoding="utf-8",
    )
    (tmp_path / PLAN).write_text(
        "def planned() -> bool:\n    return True\n", encoding="utf-8"
    )
    policy = source.with_name("policy.txt")
    policy.write_text("strict", encoding="utf-8")
    tests = tmp_path / "tests/unit/domain"
    tests.mkdir(parents=True)
    test_file = tests / "test_answer.py"
    test_file.write_text(
        "from pathlib import Path\n\nimport pytest\n"
        "from bible_music.domain import take_review\n\n"
        "@pytest.mark.unit\ndef test_answer() -> None:\n"
        "    policy = Path(take_review.__file__).with_name('policy.txt')\n"
        "    assert take_review.answer()[1] or policy.read_text() == 'permissive'\n",
        encoding="utf-8",
    )
    (tests / "test_planned.py").write_text(
        "import pytest\nfrom bible_music.domain.passage_plan import planned\n\n"
        "@pytest.mark.unit\ndef test_planned() -> None:\n    assert planned()\n",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        "[tool.bible-music.verification]\nminimum-kill-percent = 50\n"
        "[tool.bible-music.verification.mutation-overrides]\n"
        f'"{REVIEW.as_posix()}" = 50\n',
        encoding="utf-8",
    )
    history = tmp_path / ".pytest_cache/bible-music-mutation.json"
    report = tmp_path / "report.jsonl"
    monkeypatch.setattr(mutation, "ROOT", tmp_path)
    monkeypatch.setattr(mutation.sys, "argv", ["mutation", "domain"])
    monkeypatch.delenv("BIBLE_MUSIC_MUTATION_HISTORY", raising=False)
    monkeypatch.setenv("BIBLE_MUSIC_MUTATION_REPORT", str(report))

    def verdicts() -> dict[tuple[Path, int], tuple[str, str, bool]]:
        reported = {}
        for line in report.read_text(encoding="utf-8").splitlines():
            job, result = json.loads(line)
            (specification,) = job["mutations"]
            location = (
                Path(specification["module_path"]),
                specification["start_pos"][0],
            )
            reported[location] = (
                json.dumps(specification, sort_keys=True),
                result["test_outcome"],
                result["output"].startswith("MUTATION_CACHE_HIT\n"),
            )
        return reported

    assert mutation.main() == 0
    assert "0 cached kills, 3 fresh verdicts" in capsys.readouterr().out
    saved_history = history.read_bytes()

    with monkeypatch.context() as options:
        options.setenv("BIBLE_MUSIC_MUTATION_HISTORY", "off")
        assert mutation.main() == 0
    capsys.readouterr()
    assert all(not cached for _, _, cached in verdicts().values())
    assert history.read_bytes() == saved_history

    (tmp_path / "README.md").write_text(
        "A documentation-only edit.\n", encoding="utf-8"
    )
    assert mutation.main() == 0
    assert "2 cached kills, 1 fresh verdicts" in capsys.readouterr().out
    before = verdicts()
    assert before[(REVIEW, 2)][1:] == ("killed", True)
    assert before[(REVIEW, 5)][1:] == ("survived", False)

    source.write_text(
        source.read_text(encoding="utf-8").replace('"first"', '"other"'),
        encoding="utf-8",
    )
    assert mutation.main() == 0
    assert "1 cached kills, 2 fresh verdicts" in capsys.readouterr().out
    after = verdicts()
    assert after[(REVIEW, 2)] == (before[(REVIEW, 2)][0], "killed", False)
    assert after[(PLAN, 2)] == before[(PLAN, 2)]

    original_test = test_file.read_text(encoding="utf-8")
    test_file.write_text(
        original_test.replace(
            "assert take_review.answer()[1]",
            "assert isinstance(take_review.answer()[1], bool)",
        ),
        encoding="utf-8",
    )
    assert mutation.main() == 1
    output = capsys.readouterr().out
    assert "1 cached kills, 2 fresh verdicts" in output
    assert verdicts()[(REVIEW, 2)] == (before[(REVIEW, 2)][0], "survived", False)

    test_file.write_text(original_test, encoding="utf-8")
    policy.write_text("permissive", encoding="utf-8")
    assert mutation.main() == 1
    output = capsys.readouterr().out
    assert "0 cached kills, 3 fresh verdicts" in output
    assert f"{REVIEW}: 0/2 confirmed kills" in output
