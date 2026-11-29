from dataclasses import replace

import pytest

from bible_music.app.take_review.views import AuditionWindowView, TimingPrecisionView

pytestmark = [pytest.mark.component, pytest.mark.q1]


def test_a_view_rejects_none_for_a_required_field() -> None:
    window = AuditionWindowView(0, 1100, TimingPrecisionView.INFERRED)

    with pytest.raises(TypeError, match=r"AuditionWindowView\.start_ms"):
        replace(window, **{"start_ms": None})


def test_view_construction_leaves_domain_rules_to_the_domain() -> None:
    assert AuditionWindowView(20, 10, TimingPrecisionView.INFERRED).end_ms == 10
