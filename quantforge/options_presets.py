"""Build editable, same-expiry option positions from common strategy templates."""
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import Iterable, Mapping

from .options import OptionLeg, OptionsStrategy


@dataclass(frozen=True)
class PresetLeg:
    """Option leg and the zero-based index of its strike in the preset."""

    kind: str
    side: str
    strike_index: int


@dataclass(frozen=True)
class Preset:
    """Preset metadata; premiums are entered in the order of legs."""

    label: str
    strikes: tuple[float, ...]
    premiums: tuple[float, ...]
    strike_labels: tuple[str, ...]
    premium_labels: tuple[str, ...]
    legs: tuple[PresetLeg, ...]

    @property
    def strike_count(self) -> int:
        return len(self.strikes)


def _preset(label, strikes, premiums, strike_labels, *legs):
    premium_labels = tuple(
        f"{side.title()} {kind} premium ({strike_labels[index].lower()})"
        for kind, side, index in legs
    )
    return Preset(
        label, strikes, premiums, strike_labels, premium_labels,
        tuple(PresetLeg(*leg) for leg in legs),
    )


PRESETS: Mapping[str, Preset] = MappingProxyType({
    "long_straddle": _preset(
        "Long straddle", (100,), (5, 4), ("Center strike",),
        ("call", "long", 0), ("put", "long", 0),
    ),
    "bull_call_spread": _preset(
        "Bull call spread", (100, 120), (8, 3), ("Lower strike", "Upper strike"),
        ("call", "long", 0), ("call", "short", 1)
    ),
    "bear_put_spread": _preset(
        "Bear put spread", (100, 120), (3, 8), ("Lower strike", "Upper strike"),
        ("put", "short", 0), ("put", "long", 1)
    ),
    "long_strangle": _preset(
        "Long strangle", (90, 110), (2, 3), ("Put strike", "Call strike"),
        ("put", "long", 0), ("call", "long", 1),
    ),
    "iron_condor": _preset(
        "Iron condor", (80, 90, 110, 120), (1, 4, 5, 2),
        ("Long put strike", "Short put strike", "Short call strike", "Long call strike"),
        ("put", "long", 0), ("put", "short", 1), ("call", "short", 2), ("call", "long", 3),
    ),
    "iron_butterfly": _preset(
        "Iron butterfly", (90, 100, 110), (1, 5, 5, 2),
        ("Long put strike", "Center strike", "Long call strike"),
        ("put", "long", 0), ("put", "short", 1), ("call", "short", 1), ("call", "long", 2),
    ),
})


def build_preset(
    name: str,
    strikes: Iterable[float] | None = None,
    premiums: Iterable[float] | None = None,
    *,
    lot_size: int = 1,
    lots: int = 1,
) -> OptionsStrategy:
    """Build a preset from ascending distinct strikes and per-unit premiums.

    Omitted strikes or premiums use the corresponding synthetic example values.
    One premium is required per leg in the order given by PRESETS[name].legs.
    Both the lot size (units per contract) and number of lots must be positive
    integers. All legs share the same lot count, lot size and expiration.
    """
    if not isinstance(name, str) or name not in PRESETS:
        raise ValueError(f"unknown options preset: {name!r}")
    preset = PRESETS[name]
    if type(lot_size) is not int or lot_size <= 0:
        raise ValueError("lot_size must be a positive integer")
    if type(lots) is not int or lots <= 0:
        raise ValueError("lots must be a positive integer")
    strikes = preset.strikes if strikes is None else strikes
    premiums = preset.premiums if premiums is None else premiums
    if isinstance(strikes, (str, bytes)) or isinstance(premiums, (str, bytes)):
        raise ValueError("strikes and premiums must be sequences of numbers")
    try:
        strikes, premiums = tuple(strikes), tuple(premiums)
    except TypeError as exc:
        raise ValueError("strikes and premiums must be iterables of numbers") from exc
    if len(strikes) != preset.strike_count:
        raise ValueError(f"{name} requires {preset.strike_count} strike(s)")
    if len(premiums) != len(preset.legs):
        raise ValueError(f"{name} requires {len(preset.legs)} premium(s)")
    legs = [
        OptionLeg(leg.kind, leg.side, strikes[leg.strike_index], premium, lots)
        for leg, premium in zip(preset.legs, premiums)
    ]
    # OptionLeg already checked that every value is finite and positive.
    strike_values = tuple(Fraction(str(strike)) for strike in strikes)
    if any(left >= right for left, right in zip(strike_values, strike_values[1:])):
        raise ValueError("strikes must be strictly increasing")
    return OptionsStrategy(legs, multiplier=lot_size)
