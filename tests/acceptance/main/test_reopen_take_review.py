import pytest

from .take_review_scenario import TakeReviewScenario

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


def test_a_producer_reopens_a_saved_omission_and_its_audition_window(
    saved_omission: str, producer: TakeReviewScenario
) -> None:
    producer.open_saved_review(saved_omission)

    producer.expect_revisions(
        take_id="repeated-chorus",
        audio_revision="7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
        arrangement_id="repeated-chorus",
        arrangement_revision="1",
    )
    producer.expect_observed_words("we sing joy give thanks give thanks")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
