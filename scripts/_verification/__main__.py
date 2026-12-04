"""Run the full offline gate or select pytest cases and NFR checks."""

import argparse
import shlex
import subprocess
import sys
from functools import partial

from .config import (
    ROOT,
    SOURCE_PACKAGE,
    TEST_SCOPES,
    package_test_paths,
    source_packages,
)

QUADRANTS = ("q1", "q2", "q3", "q4")
NFR_CHECKS = ("portfolio", "lint", "architecture", "mutation")


def parse_list(value: str, *, allowed: tuple[str, ...]) -> tuple[str, ...]:
    selections = tuple(dict.fromkeys(item.strip() for item in value.split(",")))
    if set(selections).difference(allowed):
        raise argparse.ArgumentTypeError(f"expected values from {', '.join(allowed)}")
    return selections


def run(*command: str) -> int:
    print(f"+ {shlex.join(command)}", flush=True)
    return subprocess.run(command, cwd=ROOT, check=False).returncode


def run_tests(
    package: str | None,
    scopes: tuple[str, ...],
    quadrants: tuple[str, ...],
    *,
    acceptance: bool,
) -> int:
    paths = package_test_paths(ROOT, package) if package else ("tests",)
    if not paths:
        print(f"No test directories for package {package}.", file=sys.stderr)
        return 5

    marker_groups = [
        f"({' or '.join(group)})" for group in (scopes, quadrants) if group
    ]
    if acceptance:
        marker_groups.append("acceptance")
    markers = ("-m", " and ".join(marker_groups)) if marker_groups else ()
    return run(sys.executable, "-m", "pytest", *markers, *paths)


def run_nfr(check: str, package: str | None, *, full: bool) -> int:
    match check:
        case "architecture":
            if not full:
                status = run(sys.executable, "-m", "pytest", "tests/architecture")
                if status:
                    return status
            return run("lint-imports", "--no-cache")
        case "lint" if package:
            args = (
                (SOURCE_PACKAGE / package).as_posix(),
                *package_test_paths(ROOT, package),
            )
        case "mutation" if package:
            args = (package,)
        case _:
            args = ()
    return run(sys.executable, "-m", f"scripts._verification.{check}", *args)


def main() -> int:
    parser = argparse.ArgumentParser(prog="verify.sh", description=__doc__)
    parser.add_argument(
        "--package", choices=source_packages(ROOT), help="Python package to verify"
    )
    parser.add_argument(
        "--scope",
        default=(),
        type=partial(parse_list, allowed=TEST_SCOPES),
        help=f"pytest scopes, comma-separated ({', '.join(TEST_SCOPES)})",
    )
    parser.add_argument(
        "--quadrant",
        default=(),
        type=partial(parse_list, allowed=QUADRANTS),
        help=f"pytest quadrants, comma-separated ({', '.join(QUADRANTS)})",
    )
    parser.add_argument(
        "--acceptance",
        action="store_true",
        help="select executable acceptance examples",
    )
    parser.add_argument(
        "--nfr",
        default=(),
        type=partial(parse_list, allowed=NFR_CHECKS),
        help=f"standalone checks, comma-separated ({', '.join(NFR_CHECKS)})",
    )
    args = parser.parse_args()

    test_filters = any((args.scope, args.quadrant, args.acceptance))
    full = not any((args.package, test_filters, args.nfr))
    if test_filters or not args.nfr:
        status = run_tests(
            args.package, args.scope, args.quadrant, acceptance=args.acceptance
        )
        if status:
            return status
    for check in NFR_CHECKS if full else args.nfr:
        status = run_nfr(check, args.package, full=full)
        if status:
            return status
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
