"""Paper portfolio — cash + positions + trade history.

Everything is notional USDC. No wallet, no keys, no transactions. The ledger
is the single source of truth for equity; every mutation goes through here so
the journal and the reports can never disagree with the books.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Position:
    symbol: str
    qty: float
    entry_price: float
    entry_day: int
    entry_date: str
    stop_price: float = 0.0
    cost_usd: float = 0.0

    def market_value(self, price: float) -> float:
        return self.qty * price

    def pnl_usd(self, price: float) -> float:
        return self.qty * price - self.cost_usd

    def pnl_pct(self, price: float) -> float:
        if self.cost_usd <= 0:
            return 0.0
        return self.pnl_usd(price) / self.cost_usd


@dataclass
class Trade:
    day: int
    date: str
    symbol: str
    side: str  # BUY | SELL
    qty: float
    price: float
    notional_usd: float
    fee_usd: float
    reason: str
    pnl_usd: float | None = None


@dataclass
class Portfolio:
    cash_usd: float
    positions: dict[str, Position] = field(default_factory=dict)
    trades: list[Trade] = field(default_factory=list)

    def equity(self, prices: dict[str, float]) -> float:
        total = self.cash_usd
        for symbol, pos in self.positions.items():
            total += pos.market_value(prices.get(symbol, pos.entry_price))
        return total

    def deployed_usd(self, prices: dict[str, float]) -> float:
        return sum(
            pos.market_value(prices.get(s, pos.entry_price))
            for s, pos in self.positions.items()
        )

    def open_position(self, symbol: str, qty: float, price: float, fee_usd: float,
                      day: int, date: str, stop_price: float) -> Trade:
        notional = qty * price
        if notional + fee_usd > self.cash_usd + 1e-9:
            raise ValueError(
                f"insufficient cash: need ${notional + fee_usd:,.2f}, "
                f"have ${self.cash_usd:,.2f}"
            )
        self.cash_usd -= notional + fee_usd
        self.positions[symbol] = Position(
            symbol=symbol, qty=qty, entry_price=price, entry_day=day,
            entry_date=date, stop_price=stop_price, cost_usd=notional,
        )
        trade = Trade(day, date, symbol, "BUY", qty, price, notional, fee_usd,
                      reason="entry")
        self.trades.append(trade)
        return trade

    def close_position(self, symbol: str, price: float, fee_usd: float,
                       day: int, date: str, reason: str) -> Trade:
        pos = self.positions.pop(symbol)
        proceeds = pos.qty * price
        pnl = proceeds - pos.cost_usd - fee_usd
        self.cash_usd += proceeds - fee_usd
        trade = Trade(day, date, symbol, "SELL", pos.qty, price, proceeds,
                      fee_usd, reason=reason, pnl_usd=pnl)
        self.trades.append(trade)
        return trade

    def summary(self, prices: dict[str, float]) -> dict:
        equity = self.equity(prices)
        wins = [t for t in self.trades if t.side == "SELL" and (t.pnl_usd or 0) > 0]
        losses = [t for t in self.trades if t.side == "SELL" and (t.pnl_usd or 0) <= 0]
        return {
            "equity_usd": round(equity, 2),
            "cash_usd": round(self.cash_usd, 2),
            "open_positions": len(self.positions),
            "total_trades": len([t for t in self.trades if t.side == "SELL"]),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(len(wins) / max(1, len(wins) + len(losses)), 3),
            "total_fees_usd": round(sum(t.fee_usd for t in self.trades), 2),
        }
