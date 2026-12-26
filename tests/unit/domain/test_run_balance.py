import pytest

from bible_music.domain.run_balance import RunBalance
from bible_music.domain.usd import USD

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_a_balance_requires_each_dollar_amount_to_be_named() -> None:
    with pytest.raises(TypeError):
        RunBalance(USD(1_000), USD(50), USD(300), USD(230))


def test_reservations_commit_funds_before_they_count_as_spending() -> None:
    balance = RunBalance(
        cap=USD(1_000), reserved=USD(50), calculated=USD(300), settled=USD(230)
    )
    assert balance.spent == USD(530)
    assert balance.committed == USD(580)
    assert balance.available == USD(420)
    assert balance.overrun == USD(0)


@pytest.mark.parametrize("cap", [104, 105, 106], ids=["over", "exact", "under"])
def test_available_and_overrun_account_for_the_gap_exactly_once(cap: int) -> None:
    balance = RunBalance(
        cap=USD(cap), reserved=USD(45), calculated=USD(0), settled=USD(60)
    )
    assert balance.cap + balance.overrun == USD(105) + balance.available
    assert min(balance.available, balance.overrun) == USD(0)


@pytest.mark.parametrize("missing", ["cap", "reserved", "calculated", "settled"])
def test_an_unknown_amount_is_never_a_zero(missing: str) -> None:
    amounts = dict.fromkeys(("cap", "reserved", "calculated", "settled"), USD(0))
    with pytest.raises(ValueError, match="USD"):
        RunBalance(**{**amounts, missing: None})
