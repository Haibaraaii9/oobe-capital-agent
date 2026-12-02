"""Mandate loading and validation.

The mandate is the agent's constitution: universe, strategy parameters, risk
limits. It is loaded from mandate.json and validated strictly — an invalid
mandate refuses to run rather than trading on bad limits.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


class MandateError(ValueError):
    """Raised when the mandate file is missing, malformed, or unsafe."""


@dataclass
class Asset:
    symbol: str
    mint: str
    decimals: int
    max_weight: float


@dataclass
class Mandate:
    name: str
    version: str
    mode: str
    starting_capital_usd: float
    cash_symbol: str
    universe: dict[str, Asset] = field(default_factory=dict)
    strategy: dict = field(default_factory=dict)
    risk: dict = field(default_factory=dict)
    execution: dict = field(default_factory=dict)
    description: str = ""

    # --- typed accessors -------------------------------------------------
    @property
    def symbols(self) -> list[str]:
        return sorted(self.universe)

    def max_weight(self, symbol: str) -> float:
        return self.universe[symbol].max_weight

    def max_order_usd(self) -> float:
        return float(self.risk["max_order_usd"])

    def daily_spend_cap_usd(self) -> float:
        return float(self.risk["daily_spend_cap_usd"])

    def max_positions(self) -> int:
        return int(self.strategy["max_positions"])

    def max_deployed_pct(self) -> float:
        return float(self.risk["max_deployed_pct"])

    def max_drawdown_halt_pct(self) -> float:
        return float(self.risk["max_drawdown_halt_pct"])

    def fee_pct(self) -> float:
        return float(self.risk["fee_pct"])

    def risk_per_trade_pct(self) -> float:
        return float(self.strategy["risk_per_trade_pct"])


def load_mandate(path: str | None = None) -> Mandate:
    """Load and validate mandate.json. Raises MandateError on any problem."""
    path = path or os.path.join(os.path.dirname(os.path.dirname(__file__)), "mandate.json")
    if not os.path.exists(path):
        raise MandateError(f"mandate file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (json.JSONDecodeError, OSError) as exc:
        raise MandateError(f"cannot read mandate {path}: {exc}") from exc

    if raw.get("mode") != "paper":
        raise MandateError(
            f"mandate mode must be 'paper' (got {raw.get('mode')!r}); "
            "this repository never trades live funds"
        )
    capital = float(raw.get("starting_capital_usd", 0) or 0)
    if capital <= 0:
        raise MandateError("starting_capital_usd must be > 0")
    universe_raw = raw.get("universe") or {}
    if not universe_raw:
        raise MandateError("universe is empty")
    universe: dict[str, Asset] = {}
    total_weight = 0.0
    for symbol, spec in universe_raw.items():
        mint = str(spec.get("mint", "")).strip()
        if len(mint) < 32:
            raise MandateError(f"universe {symbol}: mint looks invalid: {mint!r}")
        decimals = int(spec.get("decimals", 0))
        if not 0 <= decimals <= 18:
            raise MandateError(f"universe {symbol}: bad decimals {decimals}")
        weight = float(spec.get("max_weight", 0) or 0)
        if not 0 < weight <= 1:
            raise MandateError(f"universe {symbol}: bad max_weight {weight}")
        total_weight += weight
        universe[symbol] = Asset(symbol=symbol, mint=mint, decimals=decimals, max_weight=weight)
    if total_weight > 1.0 + 1e-9:
        raise MandateError(f"sum of max_weight ({total_weight}) exceeds 1.0")

    strategy = dict(raw.get("strategy") or {})
    risk = dict(raw.get("risk") or {})
    for key in ("fast_sma", "slow_sma", "momentum_days", "max_positions"):
        if int(strategy.get(key, 0) or 0) <= 0:
            raise MandateError(f"strategy.{key} must be > 0")
    if int(strategy["fast_sma"]) >= int(strategy["slow_sma"]):
        raise MandateError("strategy.fast_sma must be < strategy.slow_sma")
    for key in ("max_order_usd", "daily_spend_cap_usd", "max_drawdown_halt_pct", "fee_pct"):
        if float(risk.get(key, 0) or 0) < 0:
            raise MandateError(f"risk.{key} must be >= 0")
    if float(risk["max_order_usd"]) > capital:
        raise MandateError("risk.max_order_usd exceeds starting capital")

    return Mandate(
        name=str(raw.get("name", "mandate")),
        version=str(raw.get("version", "1")),
        mode="paper",
        starting_capital_usd=capital,
        cash_symbol=str(raw.get("cash_symbol", "USDC")),
        universe=universe,
        strategy=strategy,
        risk=risk,
        execution=dict(raw.get("execution") or {}),
        description=str(raw.get("description", "")),
    )
