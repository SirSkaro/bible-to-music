import ast
from collections.abc import Iterator
from importlib.util import resolve_name
from pathlib import Path
from sys import stdlib_module_names

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "bible_music"
DOMAIN = "bible_music.domain"

pytestmark = [pytest.mark.nfr, pytest.mark.q4]


def imports_in(path: Path) -> Iterator[tuple[int, str]]:
    package = ".".join(path.parent.relative_to(PACKAGE.parent).parts)
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from ((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            name = "." * node.level + (node.module or "")
            yield node.lineno, resolve_name(name, package)


def test_domain_imports_only_the_standard_library_and_the_domain() -> None:
    paths = [PACKAGE / "__init__.py", *(PACKAGE / "domain").rglob("*.py")]
    forbidden = [
        f"{path.relative_to(ROOT)}:{line} imports {module}"
        for path in paths
        for line, module in imports_in(path)
        if module.split(".")[0] not in stdlib_module_names
        and module != DOMAIN
        and not module.startswith(f"{DOMAIN}.")
    ]
    assert not forbidden, "\n".join(forbidden)


def test_production_modules_cannot_import_test_support() -> None:
    forbidden = [
        f"{path.relative_to(ROOT)}:{line} imports {module}"
        for path in PACKAGE.rglob("*.py")
        for line, module in imports_in(path)
        if module.partition(".")[0] == "tests"
    ]
    assert not forbidden, "\n".join(forbidden)
