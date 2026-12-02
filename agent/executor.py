"""Paper executor — simulated fills against live market data.

A fill is priced at the quoted market price plus a slippage model
(base + size-vs-liquidity) and minus the mandate fee. The executor never
touches a wallet, a keypair, or a chain: there is no live-trading code path
in this repository by design.

Live execution is intentionally out of scope: going live means funding a
wallet and signing transactions, which only the owner does, through
Steve Capital (which shows an unsigned transaction preview for the owner
to sign). The agent's decision journal is exportable so the same decisions
can be executed there.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Fill:
    symbol: str
    side: str
    qty: float
    quoted_price: float
    fill_price: float
    notional_usd: float
    fee_usd: float
    slippage_pct: float
    liquidity_usd: float | None


class PaperExecutor:
    def __init__(self, mandate) -> None:
        ex = mandate.execution
        self.slippage_base = float(ex.get("slippage_base_pct", 0.001))
        self.slippage_per_100 = float(ex.get("slippage_per_100usd_pct", 0.0005))
        self.fee_pct = float(mandate.risk["fee_pct"])

    def estimate_slippage(self, notional_usd: float,
                          liquidity_usd: float | None) -> float:
        slip = self.slippage_base + self.slippage_per_100 * (notional_usd / 100.0)
        if liquidity_usd and liquidity_usd > 0:
            # big orders against thin pools slip more
            slip += min(0.02, notional_usd / liquidity_usd)
        return min(slip, 0.05)

    def quote(self, symbol: str, price: float, liquidity_usd: float | None,
              notional_usd: float) -> tuple[float, float]:
        """Return (fill_price, slippage_pct) for a BUY of this size."""
        slip = self.estimate_slippage(notional_usd, liquidity_usd)
        return price * (1.0 + slip), slip

    def execute_buy(self, symbol: str, price: float, liquidity_usd: float | None,
                    notional_usd: float) -> Fill:
        fill_price, slip = self.quote(symbol, price, liquidity_usd, notional_usd)
        qty = notional_usd / fill_price
        fee = notional_usd * self.fee_pct
        return Fill(symbol, "BUY", qty, price, fill_price, notional_usd, fee,
                    slip, liquidity_usd)

    def execute_sell(self, symbol: str, price: float, liquidity_usd: float | None,
                     qty: float) -> Fill:
        notional = qty * price
        slip = self.estimate_slippage(notional, liquidity_usd)
        fill_price = price * (1.0 - slip)
        fee = qty * fill_price * self.fee_pct
        return Fill(symbol, "SELL", qty, price, fill_price, notional, fee,
                    slip, liquidity_usd)


def assert_live_is_disabled() -> None:
    """Live trading is not implemented in this repository. Any caller that
    wants to move real funds must do it outside this codebase, with the
    owner's funded wallet and explicit signature (e.g. Steve Capital)."""
    raise RuntimeError(
        "LIVE trading is disabled by design in this repository. "
        "This agent paper-trades only. To move real funds, fund a wallet "
        "and execute through Steve Capital, where the owner reviews and "
        "signs every transaction."
    )
