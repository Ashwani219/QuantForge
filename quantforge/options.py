"""Educational, same-expiry options payoff; no pricing or execution model."""
from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable


def _number(value, label):
    try:
        if isinstance(value, bool):
            raise ValueError
        return Fraction(str(value))
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"{label} must be a finite number") from exc


@dataclass(frozen=True)
class OptionLeg:
    kind: str
    side: str
    strike: float
    premium: float
    quantity: int = 1

    def __post_init__(self):
        if self.kind not in ("call", "put"):
            raise ValueError("kind must be call or put")
        if self.side not in ("long", "short"):
            raise ValueError("side must be long or short")
        if type(self.quantity) is not int or self.quantity < 1:
            raise ValueError("quantity must be a positive integer")
        if _number(self.strike, "strike") <= 0:
            raise ValueError("strike must be positive")
        if _number(self.premium, "premium") < 0:
            raise ValueError("premium cannot be negative")


@dataclass(frozen=True)
class PayoffSummary:
    min_pnl: float
    max_pnl: float
    # Each pair gives an inclusive zero-P&L interval. Equal limits are points.
    # A None upper limit means the interval extends indefinitely.
    break_evens: tuple[tuple[float, float | None], ...]


class OptionsStrategy:
    """A combination of legs on one underlying at one common expiry."""

    def __init__(self, legs: Iterable[OptionLeg], *, multiplier: float = 1):
        legs = tuple(legs)
        factor = _number(multiplier, "multiplier")
        if not legs or not all(isinstance(leg, OptionLeg) for leg in legs):
            raise ValueError("provide at least one OptionLeg")
        if factor <= 0:
            raise ValueError("multiplier must be positive")
        self._legs = tuple(
            (leg.kind, (1 if leg.side == "long" else -1) * leg.quantity * factor,
             _number(leg.strike, "strike"), _number(leg.premium, "premium"))
            for leg in legs
        )

    def _pnl(self, spot):
        return sum(
            weight * (max(0, spot - strike if kind == "call" else strike - spot)
                      - premium)
            for kind, weight, strike, premium in self._legs
        )

    def payoff(self, spot: float) -> float:
        """Return total expiry P&L, including signed premiums."""
        spot = _number(spot, "spot")
        if spot < 0:
            raise ValueError("spot cannot be negative")
        return float(self._pnl(spot))

    def profile(self, spots: Iterable[float]) -> list[tuple[float, float]]:
        """Return (expiry spot, P&L) pairs in caller-supplied order."""
        return [(float(_number(spot, "spot")), self.payoff(spot)) for spot in spots]

    def summary(self) -> PayoffSummary:
        """Find exact knots and zero runs; infinite bounds use +/-inf."""
        knots = sorted({Fraction(0), *(strike for _, _, strike, _ in self._legs)})
        values = [self._pnl(spot) for spot in knots]
        intervals = []

        def add(lo, hi):
            if intervals and intervals[-1][1] == lo:
                intervals[-1] = (intervals[-1][0], hi)
            else:
                intervals.append((lo, hi))

        for x, y, a, b in zip(knots, knots[1:], values, values[1:]):
            if a == 0:
                add(x, y if b == 0 else x)
            elif a * b < 0:
                root = x - a * (y - x) / (b - a)
                add(root, root)

        slope = sum(weight for kind, weight, _, _ in self._legs if kind == "call")
        x, a = knots[-1], values[-1]
        if a == 0:
            add(x, None if slope == 0 else x)
        elif a * slope < 0:
            root = x - a / slope
            add(root, root)
        return PayoffSummary(
            float("-inf") if slope < 0 else float(min(values)),
            float("inf") if slope > 0 else float(max(values)),
            tuple((float(lo), None if hi is None else float(hi)) for lo, hi in intervals),
        )
