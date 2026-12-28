from inspect import Parameter, signature

import pytest

from bible_music.app.generation.ports.outbound import RecoveryChecks

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_scheduling_requires_naming_the_failure_count_and_permission_to_retry() -> None:
    # A zero failure count and a pause are independent, even though False == 0.
    parameters = signature(RecoveryChecks.schedule_check).parameters
    assert parameters["failures"].kind is Parameter.KEYWORD_ONLY
    assert parameters["automatic"].kind is Parameter.KEYWORD_ONLY
