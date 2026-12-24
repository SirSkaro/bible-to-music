"""Exact, nonnegative dollar amounts for production accounting."""

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class USD:
    billionths: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.billionths, int)
            or isinstance(self.billionths, bool)
            or self.billionths < 0
        ):
            raise ValueError("USD requires whole, nonnegative billionths of a dollar.")

    def __add__(self, other: "USD") -> "USD":
        return USD(self.billionths + other.billionths)

    def excess_over(self, other: "USD") -> "USD":
        return USD(max(0, self.billionths - other.billionths))


ZERO_USD = USD(0)
