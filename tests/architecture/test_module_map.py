import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = [pytest.mark.nfr, pytest.mark.q4]


def test_module_map_refreshes_after_import_changes(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for filename in ("refresh_module_map.py", "module_map.html"):
        shutil.copyfile(ROOT / "scripts" / filename, scripts / filename)
    package = tmp_path / "src" / "bible_music"
    package.mkdir(parents=True)
    for filename in ("__init__.py", "arrangement.py", "take_review.py"):
        (package / filename).touch()
    artifact = tmp_path / "docs" / "ground-truth" / "module-map.html"
    command = [sys.executable, str(scripts / "refresh_module_map.py"), "--hook"]

    subprocess.run(command, check=True, cwd=package)
    for kind in ("packages", "classes"):
        diagram = artifact.with_name(f"{kind}_bible_music.html")
        assert "classDiagram" in diagram.read_text(encoding="utf-8")
    initial = artifact.read_text(encoding="utf-8")
    before = artifact.stat().st_mtime_ns
    subprocess.run(command, check=True, cwd=package)
    assert artifact.stat().st_mtime_ns == before

    (package / "take_review.py").write_text(
        "from . import arrangement\n", encoding="utf-8"
    )
    subprocess.run(command, check=True, cwd=package)
    updated = artifact.read_text(encoding="utf-8")
    match = re.search(
        r'<script type="application/json" id="graph">(.*?)</script>', updated, re.S
    )
    assert match is not None
    assert updated != initial
    assert json.loads(match[1]) == {
        "modules": [
            ["bible_music", "src/bible_music/__init__.py"],
            ["bible_music.arrangement", "src/bible_music/arrangement.py"],
            ["bible_music.take_review", "src/bible_music/take_review.py"],
        ],
        "imports": [["bible_music.take_review", "bible_music.arrangement", [1]]],
    }
