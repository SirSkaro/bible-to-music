from dataclasses import replace

import pytest

from bible_music.passage_planning.app.views import (
    PassagePlanPreviewView,
    ScriptureRangeView,
)


def test_a_view_rejects_none_in_a_collection_of_required_values() -> None:
    source = ScriptureRangeView("synthetic", 0, 5)
    preview = PassagePlanPreviewView(source, frozenset(), (), (source,), ())

    with pytest.raises(TypeError, match=r"PassagePlanPreviewView\.song_passages"):
        replace(preview, **{"song_passages": (None,)})
