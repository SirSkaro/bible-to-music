"""Read the thresholds shared by the offline verification commands."""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

SOURCE_PACKAGE = Path("src/bible_music")
ROOT = Path(__file__).resolve().parents[2]
TEST_SCOPES = ("unit", "component", "functional", "nfr")


@dataclass(frozen=True)
class VerificationSettings:
    minimum_kill_percent: int
    mutation_package_overrides: dict[str, int]
    mutation_overrides: dict[Path, int]
    complexity_overrides: dict[Path, int]

    def mutation_floor_for(self, module: Path) -> int:
        package = module.relative_to(SOURCE_PACKAGE).parts[0]
        package_floor = self.mutation_package_overrides.get(
            package, self.minimum_kill_percent
        )
        return self.mutation_overrides.get(module, package_floor)


@dataclass(frozen=True)
class PortfolioThresholds:
    minimum_unit_percent: int
    maximum_component_percent: int
    maximum_functional_percent: int


def mutation_modules(root: Path) -> set[Path]:
    return {
        path.relative_to(root)
        for path in (root / SOURCE_PACKAGE).rglob("*.py")
        if path.name != "__init__.py"
    }


def source_packages(root: Path) -> tuple[str, ...]:
    return tuple(
        sorted(
            path.parent.name for path in (root / SOURCE_PACKAGE).glob("*/__init__.py")
        )
    )


def package_test_paths(
    root: Path,
    package: str,
    directories: tuple[str, ...] = (*TEST_SCOPES, "acceptance"),
) -> tuple[str, ...]:
    candidates = (Path("tests") / directory / package for directory in directories)
    return tuple(path.as_posix() for path in candidates if (root / path).is_dir())


def _verification_config(root: Path) -> Mapping[str, object]:
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    config = tomllib.loads(text)["tool"]["bible-music"]["verification"]
    known_keys = {
        "minimum-kill-percent",
        "mutation-package-overrides",
        "mutation-overrides",
        "complexity-overrides",
        "test-portfolio",
    }
    if unknown_keys := config.keys() - known_keys:
        raise ValueError(
            f"Unknown verification settings: {', '.join(sorted(unknown_keys))}"
        )
    return config


def load_verification_settings(root: Path) -> VerificationSettings:
    config = _verification_config(root)
    floor = _threshold(
        config.get("minimum-kill-percent"), "minimum-kill-percent", 0, 100
    )
    mutation = _overrides(root, config, "mutation-overrides", 0, 100)
    complexity = _overrides(root, config, "complexity-overrides", 1)
    if unknown_modules := mutation.keys() - mutation_modules(root):
        paths = ", ".join(str(module) for module in sorted(unknown_modules))
        raise ValueError(f"Mutation overrides require a covered source module: {paths}")
    package_overrides = _package_thresholds(root, config)
    return VerificationSettings(floor, package_overrides, mutation, complexity)


def _package_thresholds(root: Path, config: Mapping[str, object]) -> dict[str, int]:
    key = "mutation-package-overrides"
    table = config.get(key, {})
    if not isinstance(table, dict):
        raise ValueError(f"{key} must be a table of package names and thresholds")
    if unknown := table.keys() - set(source_packages(root)):
        raise ValueError(f"{key} requires known packages: {', '.join(sorted(unknown))}")
    return {
        package: _threshold(value, f"{key}.{package}", 0, 100)
        for package, value in table.items()
    }


def load_portfolio_thresholds(root: Path) -> PortfolioThresholds:
    table = _verification_config(root).get("test-portfolio")
    if not isinstance(table, dict):
        raise ValueError("test-portfolio must be a table of scope thresholds")

    keys = (
        "minimum-unit-percent",
        "maximum-component-percent",
        "maximum-functional-percent",
    )
    if unknown_keys := table.keys() - set(keys):
        raise ValueError(
            f"Unknown test-portfolio settings: {', '.join(sorted(unknown_keys))}"
        )
    return PortfolioThresholds(
        *(_threshold(table.get(key), f"test-portfolio.{key}", 0, 100) for key in keys)
    )


def _overrides(
    root: Path,
    config: Mapping[str, object],
    name: str,
    minimum: int,
    maximum: int | None = None,
) -> dict[Path, int]:
    table = config.get(name, {})
    if not isinstance(table, dict):
        raise ValueError(f"{name} must be a table of module paths and thresholds")
    overrides = {}
    for key, value in table.items():
        module = Path(key)
        path = root / module
        if (
            key != module.as_posix()
            or module.is_absolute()
            or ".." in module.parts
            or module.suffix != ".py"
            or not path.is_file()
            or not path.resolve().is_relative_to(root)
        ):
            raise ValueError(
                f"{name} requires a repository-relative Python file: {key!r}"
            )
        overrides[module] = _threshold(value, f"{name}[{key!r}]", minimum, maximum)
    return overrides


def _threshold(
    value: object, name: str, minimum: int, maximum: int | None = None
) -> int:
    if (
        type(value) is not int
        or value < minimum
        or (maximum is not None and value > maximum)
    ):
        bounds = (
            f"{minimum}–{maximum}" if maximum is not None else f"at least {minimum}"
        )
        raise ValueError(f"{name} must be an integer {bounds}")
    return value
