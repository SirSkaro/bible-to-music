"""The financial position of one production run at a point in time."""

from dataclasses import dataclass

from .usd import USD


@dataclass(frozen=True, kw_only=True)
class RunBalance:
    """The unspent budget or overrun after all commitments in one run.

    Conservation requires cap + overrun = committed + available.
    Complementarity requires min(available, overrun) = 0. Together they
    fix both nonnegative amounts. At the cap, reporting a cent in each
    column would conserve funds but invent spending authority.

    See ADR 0002, “Run balance”, for the separate bound on overruns.
    """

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
