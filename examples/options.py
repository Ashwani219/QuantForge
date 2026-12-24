"""Run from the repository root: python -m examples.options."""
from quantforge import OptionLeg, OptionsStrategy


def main():
    strategies = {
        "Long straddle": OptionsStrategy([
            OptionLeg("call", "long", 100, 5), OptionLeg("put", "long", 100, 5)
        ]),
        "Bull call spread": OptionsStrategy([
            OptionLeg("call", "long", 100, 8), OptionLeg("call", "short", 120, 3)
        ]),
    }
    for name, strategy in strategies.items():
        print(name)
        print("  Expiry spot / P&L:", strategy.profile([80, 90, 100, 110, 120, 130]))
        print("  Summary:", strategy.summary())


if __name__ == "__main__":
    main()
