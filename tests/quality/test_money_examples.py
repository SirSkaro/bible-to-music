"""Keep the dollar amounts in worked examples independent of display rounding."""

import pytest

from bible_music.domain.usd import USD
from tests.fixtures.money import dollars

pytestmark = [pytest.mark.nfr, pytest.mark.q1]


def test_example_prices_preserve_the_entire_dollar_amount() -> None:
    assert dollars("3") == USD(3_000_000_000)
    assert dollars("1.75") == USD(1_750_000_000)
    assert dollars("0.045000001") == USD(45_000_001)


@pytest.mark.parametrize("invalid", ["0.0000000001", "-1", "1/3"])
def test_example_prices_must_be_exact_nonnegative_decimal_amounts(invalid: str) -> None:
    with pytest.raises(ValueError, match="Expected dollars"):
        dollars(invalid)
