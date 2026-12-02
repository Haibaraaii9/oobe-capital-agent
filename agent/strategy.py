"""Signal engine — trend + momentum + volatility sizing + regime guard.

Rules (all parameters come from the mandate, nothing is hardcoded magic):
  * Trend: fast SMA above slow SMA = uptrend, below = downtrend.
  * Momentum: 14-day return must be positive to enter.
  * Volatility: 14-day realised volatility must be below the mandate cap;
    frothy, untradeable chop is skipped.
  * Regime: the regime asset (SOL) must itself be above its slow SMA before
    ANY new entry is allowed. In a bear regime the agent only manages exits.
  * Sizing: volatility-targeted — risk 1% of equity per trade, sized so a
    2x ATR move against us loses at most the risk budget, capped by the
    asset's max_weight.
  * Exits: trend flip, trailing stop (2x ATR from entry), take-profit
    (+25%), or max-hold days — whichever comes first.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class Signal:
    symbol: str
    action: str  # "BUY", "SELL", "HOLD"
    reason: str
    size_usd: float = 0.0
    price: float = 0.0


def sma(values: list[float], period: int) -> float | None:
    """Simple moving average of the last `period` values, or None."""
    if len(values) < period or period <= 0:
        return None
    return sum(values[-period:]) / period


def daily_returns(closes: list[float]) -> list[float]:
    out = []
    for prev, cur in zip(closes, closes[1:]):
        if prev > 0:
            out.append(cur / prev - 1.0)
    return out


def realized_vol(closes: list[float], days: int = 14) -> float | None:
    """Annualised-free realised volatility: stdev of daily returns."""
    rets = daily_returns(closes)[-days:]
    if len(rets) < 5:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    return math.sqrt(var)


def atr(closes: list[float], days: int = 14) -> float | None:
    """Average true range proxy on closes only (|close - prev close|)."""
    diffs = [abs(b - a) for a, b in zip(closes, closes[1:])][-days:]
    if len(diffs) < 5:
        return None
    return sum(diffs) / len(diffs)


def momentum(closes: list[float], days: int = 14) -> float | None:
    if len(closes) < days + 1:
        return None
    base = closes[-days - 1]
    if base <= 0:
        return None
    return closes[-1] / base - 1.0


class Strategy:
    def __init__(self, mandate) -> None:
        s = mandate.strategy
        self.fast = int(s["fast_sma"])
        self.slow = int(s["slow_sma"])
        self.momentum_days = int(s["momentum_days"])
        self.vol_days = int(s["vol_days"])
        self.max_vol = float(s["max_vol_daily"])
        self.max_hold_days = int(s["max_hold_days"])
        self.take_profit_pct = float(s["take_profit_pct"])
        self.stop_atr_mult = float(s["stop_atr_mult"])
        self.risk_per_trade = float(s["risk_per_trade_pct"])
        self.regime_symbol = str(s["regime_symbol"])
        self.regime_sma = int(s["regime_sma"])

    def warmup_bars(self) -> int:
        return max(self.slow, self.momentum_days + 1, self.vol_days + 1)

    def regime_ok(self, closes: dict[str, list[float]]) -> tuple[bool, str]:
        """Bear-regime guard: regime asset must be above its slow SMA."""
        series = closes.get(self.regime_symbol) or []
        avg = sma(series, self.regime_sma)
        if avg is None:
            return False, f"regime: not enough bars for SMA{self.regime_sma}"
        if series[-1] >= avg:
            return True, f"regime OK: {self.regime_symbol} above SMA{self.regime_sma}"
        return False, (
            f"regime BEAR: {self.regime_symbol} {series[-1]:.4g} < "
            f"SMA{self.regime_sma} {avg:.4g} — new entries blocked"
        )

    def size_position(self, equity: float, price: float, atr_value: float,
                      max_weight: float) -> float:
        """Volatility-targeted size in USD. Returns 0 when it cannot size."""
        if equity <= 0 or price <= 0 or atr_value is None or atr_value <= 0:
            return 0.0
        risk_budget = equity * self.risk_per_trade
        stop_distance = self.stop_atr_mult * atr_value
        # size so a stop-out loses at most the risk budget
        size_by_risk = risk_budget / (stop_distance / price)
        size_by_cap = equity * max_weight
        return max(0.0, min(size_by_risk, size_by_cap))

    def evaluate(self, symbol: str, closes: list[float], price: float,
                 equity: float, max_weight: float, position: dict | None,
                 day_index: int) -> Signal:
        """Decide BUY / SELL / HOLD for one asset on one day."""
        fast_avg = sma(closes, self.fast)
        slow_avg = sma(closes, self.slow)
        if fast_avg is None or slow_avg is None:
            return Signal(symbol, "HOLD", "warming up (not enough bars)")

        if position is not None:
            return self._evaluate_exit(symbol, closes, price, position, day_index)

        # --- entry checks, in order; first failure wins and is logged ---
        if fast_avg <= slow_avg:
            return Signal(symbol, "HOLD", "no uptrend (fast SMA <= slow SMA)")
        mom = momentum(closes, self.momentum_days)
        if mom is None or mom <= 0:
            return Signal(symbol, "HOLD", f"momentum not positive ({mom})")
        vol = realized_vol(closes, self.vol_days)
        if vol is None or vol > self.max_vol:
            return Signal(symbol, "HOLD", f"volatility too high ({vol})")
        atr_value = atr(closes, self.vol_days)
        size = self.size_position(equity, price, atr_value, max_weight)
        if size <= 0:
            return Signal(symbol, "HOLD", "position size rounds to zero")
        return Signal(
            symbol, "BUY",
            f"uptrend + momentum {mom:+.1%} + vol {vol:.2%} — size ${size:,.2f}",
            size_usd=size, price=price,
        )

    def _evaluate_exit(self, symbol: str, closes: list[float], price: float,
                       position: dict, day_index: int) -> Signal:
        fast_avg = sma(closes, self.fast)
        slow_avg = sma(closes, self.slow)
        entry = float(position["entry_price"])
        held = day_index - int(position["entry_day"])
        pnl_pct = price / entry - 1.0 if entry > 0 else 0.0
        stop = float(position.get("stop_price") or 0)

        if fast_avg is not None and slow_avg is not None and fast_avg <= slow_avg:
            return Signal(symbol, "SELL", f"trend flipped (fast SMA <= slow SMA), pnl {pnl_pct:+.1%}", price=price)
        if stop > 0 and price <= stop:
            return Signal(symbol, "SELL", f"trailing stop hit at {stop:.4g}, pnl {pnl_pct:+.1%}", price=price)
        if pnl_pct >= self.take_profit_pct:
            return Signal(symbol, "SELL", f"take-profit +{self.take_profit_pct:.0%}, pnl {pnl_pct:+.1%}", price=price)
        if held >= self.max_hold_days:
            return Signal(symbol, "SELL", f"max hold {self.max_hold_days}d reached, pnl {pnl_pct:+.1%}", price=price)
        # trailing stop ratchets up with price
        atr_value = atr(closes, self.vol_days)
        if atr_value:
            new_stop = price - self.stop_atr_mult * atr_value
            if new_stop > stop:
                position["stop_price"] = new_stop
        return Signal(symbol, "HOLD", f"holding, pnl {pnl_pct:+.1%}, held {held}d", price=price)
