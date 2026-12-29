import ast
from collections.abc import Iterator
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "bible_music"
ROOT_TYPES = {
    "bible_music.domain.arrangement.Arrangement",
    "bible_music.domain.finalist_list.FinalistList",
    "bible_music.domain.passage_plan.PassagePlan",
    "bible_music.domain.production_objective.ProductionObjective",
    "bible_music.domain.production_run.ProductionRun",
    "bible_music.domain.rubric_review.RubricReview",
    "bible_music.domain.take.Take",
    "bible_music.domain.take_review.TakeReview",
}
FACTORIES = {"create", "reconstitute"}
KEEPER_ONLY_FACTORY = (
    "bible_music.domain.finalist_list.FinalistList",
    "create_keeper_only_selection",
)

pytestmark = [pytest.mark.nfr, pytest.mark.q4]


def _names(tree: ast.Module, module: str) -> dict[str, str]:
    names = {
        name.rpartition(".")[2]: name
        for name in ROOT_TYPES
        if name.rpartition(".")[0] == module
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.name.partition(".")[0]
                names[alias.asname or local] = alias.name if alias.asname else local
        elif isinstance(node, ast.ImportFrom):
            origin = resolve_name(
                "." * node.level + (node.module or ""), module.rpartition(".")[0]
            )
            for alias in node.names:
                names[alias.asname or alias.name] = f"{origin}.{alias.name}"
    return names


def _scopes(
    node: ast.AST, parents: dict[ast.AST, ast.AST]
) -> Iterator[ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef]:
    while node in parents:
        node = parents[node]
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _lifecycle_calls(path: Path) -> Iterator[tuple[int, str, bool]]:
    relative = path.relative_to(PACKAGE.parent).with_suffix("")
    module = ".".join(relative.parts)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = _names(tree, module)
    parents = {
        child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
    }
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        local, separator, member = ast.unparse(call.func).partition(".")
        scopes = tuple(_scopes(call, parents))
        owner = next(
            (scope.name for scope in scopes if isinstance(scope, ast.ClassDef)), ""
        )
        qualified_owner = f"{module}.{owner}"
        target = qualified_owner if local == "cls" else names.get(local, local)
        target += separator + member
        factory_name = scopes[0].name if scopes else ""
        inside_factory = (
            qualified_owner == target
            and bool(scopes)
            and isinstance(scopes[0], ast.FunctionDef)
            and (
                factory_name in FACTORIES
                or (qualified_owner, factory_name) == KEEPER_ONLY_FACTORY
            )
        )
        yield call.lineno, target, inside_factory


def test_aggregate_root_constructors_are_called_only_by_their_factories() -> None:
    forbidden = [
        f"{path.relative_to(ROOT)}:{line} calls {target} directly"
        for path in PACKAGE.rglob("*.py")
        for line, target, inside_factory in _lifecycle_calls(path)
        if target in ROOT_TYPES and not inside_factory
    ]
    assert not forbidden, "\n".join(forbidden)


def test_only_storage_reconstitutes_aggregate_roots() -> None:
    forbidden = [
        f"{path.relative_to(ROOT)}:{line} calls {target} outside storage"
        for path in PACKAGE.rglob("*.py")
        if not path.is_relative_to(PACKAGE / "storage_adapter")
        for line, target, _ in _lifecycle_calls(path)
        if target.removesuffix(".reconstitute") in ROOT_TYPES
        and target.endswith(".reconstitute")
    ]
    assert not forbidden, "\n".join(forbidden)
