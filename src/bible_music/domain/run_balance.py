"""The financial position of one production run at a point in time."""

from dataclasses import dataclass

from .usd import USD


@dataclass(frozen=True, kw_only=True)
class RunBalance:
    cap: USD
    reserved: USD
    calculated: USD
    settled: USD

    def __post_init__(self) -> None:
        amounts = self.cap, self.reserved, self.calculated, self.settled
        if not all(isinstance(amount, USD) for amount in amounts):
            raise ValueError("A run balance requires exact USD amounts.")

    @property
    def spent(self) -> USD:
        return self.calculated + self.settled

    @property
    def committed(self) -> USD:
        return self.reserved + self.spent

    @property
    def available(self) -> USD:
        return self.cap.excess_over(self.committed)

    @property
    def overrun(self) -> USD:
        return self.committed.excess_over(self.cap)
