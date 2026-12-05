"""Refresh the checked-in Bible Music dependency diagrams."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src"
PACKAGE = "bible_music"
OUTPUT = ROOT / "docs" / "ground-truth" / "module-map.html"
TEMPLATE = Path(__file__).with_name("module_map.html")


def module_name(path: Path) -> str:
    module = path.parent if path.name == "__init__.py" else path.with_suffix("")
    return ".".join(module.relative_to(SOURCE).parts)


def snapshot() -> str:
    import grimp

    sys.path.insert(0, str(SOURCE))
    graph = grimp.build_graph(PACKAGE, cache_dir=None)
    files = sorted(
        (module_name(path), path.relative_to(ROOT).as_posix())
        for path in (SOURCE / PACKAGE).rglob("*.py")
    )
    imports = [
        (
            importer,
            imported,
            sorted(
                {
                    detail["line_number"]
                    for detail in graph.get_import_details(
                        importer=importer, imported=imported
                    )
                }
            ),
        )
        for importer, _ in files
        for imported in sorted(graph.find_modules_directly_imported_by(importer))
    ]
    modules_json = ",\n".join(f"    {json.dumps(entry)}" for entry in files)
    imports_json = ",\n".join(f"    {json.dumps(entry)}" for entry in imports)
    return (
        '{\n  "modules": [\n'
        + modules_json
        + '\n  ],\n  "imports": [\n'
        + imports_json
        + "\n  ]\n}"
    ).replace("<", r"\u003c")


def write_if_changed(path: Path, content: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as draft:
        draft.write(content)
        draft.flush()
        # Keep the previous snapshot available to readers until generation succeeds.
        Path(draft.name).chmod(0o644)
        Path(draft.name).replace(path)
    return True


def refresh() -> bool:
    matrix = TEMPLATE.read_text(encoding="utf-8").replace("<!-- GRAPH -->", snapshot())
    with TemporaryDirectory() as directory:
        subprocess.run(
            [
                sys.executable,
                "-c",
                "from pylint import run_pyreverse; run_pyreverse()",
                "--source-roots",
                "src",
                "--project",
                PACKAGE,
                "--colorized",
                "--only-classnames",
                "--output",
                "html",
                "--output-directory",
                directory,
                f"src/{PACKAGE}",
            ],
            cwd=ROOT,
            capture_output=True,
            check=True,
            text=True,
        )
        diagrams = {
            OUTPUT.with_name(path.name): path.read_text(encoding="utf-8")
            for path in Path(directory).glob("*.html")
        }
    changes = [
        write_if_changed(path, content)
        for path, content in {OUTPUT: matrix, **diagrams}.items()
    ]
    return any(changes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hook", action="store_true", help="Report failures without blocking Codex"
    )
    args = parser.parse_args()
    try:
        updated = refresh()
    except Exception as error:
        if not args.hook:
            raise
        print(
            json.dumps(
                {
                    "systemMessage": f"Diagram refresh failed: {getattr(error, 'stderr', None) or error}"
                }
            )
        )
        return
    if not args.hook:
        status = "Refreshed" if updated else "Current"
        print(f"{status}: {OUTPUT.parent.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
