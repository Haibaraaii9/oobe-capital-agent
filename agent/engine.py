"""Daily engine — one decision cycle shared by the backtester and the live
paper loop, so a backtested decision and a live decision are the same code.

A cycle:
  1. append today's closes to history
  2. regime check (SOL vs its slow SMA)
  3. for each open position: evaluate exit (trend flip / stop / TP / max hold)
  4. for each asset without a position: evaluate entry, gated by regime,
     then by the risk engine
  5. journal everything (signals, verdicts, fills, equity)
"""

from __future__ import annotations

from .executor import PaperExecutor
from .journal import Journal
from .portfolio import Portfolio
from .risk import RiskEngine
from .strategy import Strategy


class DailyEngine:
    def __init__(self, mandate, journal: Journal | None = None) -> None:
        self.mandate = mandate
        self.strategy = Strategy(mandate)
        self.risk = RiskEngine(mandate)
        self.executor = PaperExecutor(mandate)
        self.portfolio = Portfolio(cash_usd=mandate.starting_capital_usd)
        self.journal = journal
        self.history: dict[str, list[float]] = {s: [] for s in mandate.symbols}
        self.dates: list[str] = []
        self.equity_curve: list[float] = []
        self.day_index = -1
        self.rejections: list[str] = []

    # --- helpers -----------------------------------------------------------
    def _record(self, record: dict) -> None:
        if self.journal is not None:
            self.journal.append(record)

    def _atr_stop(self, symbol: str, entry_price: float) -> float:
        from .strategy import atr

        value = atr(self.history[symbol], self.strategy.vol_days)
        if value is None:
            return entry_price * 0.9
        return entry_price - self.strategy.stop_atr_mult * value

    # --- one day -----------------------------------------------------------
    def step(self, date: str, closes: dict[str, float],
             liquidity: dict[str, float | None] | None = None) -> dict:
        self.day_index += 1
        self.dates.append(date)
        for symbol, price in closes.items():
            if symbol in self.history:
                self.history[symbol].append(price)
        liquidity = liquidity or {}
        equity = self.portfolio.equity(closes)
        self.risk.new_day(date, equity)

        regime_ok, regime_note = self.strategy.regime_ok(self.history)
        signals: list[dict] = []
        fills: list[dict] = []

        # 1. exits first — freeing capital before new entries
        for symbol in sorted(list(self.portfolio.positions)):
            pos = self.portfolio.positions[symbol]
            position = {
                "entry_price": pos.entry_price,
                "entry_day": pos.entry_day,
                "stop_price": pos.stop_price,
            }
            sig = self.strategy.evaluate(
                symbol, self.history[symbol], closes[symbol], equity,
                self.mandate.max_weight(symbol), position, self.day_index,
            )
            # trailing stop may have ratcheted up inside evaluate
            pos.stop_price = position.get("stop_price", pos.stop_price)
            signals.append({"symbol": symbol, "action": sig.action,
                            "reason": sig.reason})
            if sig.action == "SELL":
                fill = self.executor.execute_sell(
                    symbol, closes[symbol], liquidity.get(symbol), pos.qty
                )
                trade = self.portfolio.close_position(
                    symbol, fill.fill_price, fill.fee_usd,
                    self.day_index, date, sig.reason,
                )
                self.risk.record_close(trade.pnl_usd or 0.0, symbol, self.day_index)
                fills.append({"symbol": symbol, "side": "SELL",
                              "qty": round(fill.qty, 6),
                              "price": round(fill.fill_price, 6),
                              "pnl_usd": round(trade.pnl_usd or 0.0, 2),
                              "reason": sig.reason})

        # 2. entries (regime-gated, then risk-gated)
        equity = self.portfolio.equity(closes)
        for symbol in self.mandate.symbols:
            if symbol in self.portfolio.positions:
                continue
            sig = self.strategy.evaluate(
                symbol, self.history[symbol], closes[symbol], equity,
                self.mandate.max_weight(symbol), None, self.day_index,
            )
            signals.append({"symbol": symbol, "action": sig.action,
                            "reason": sig.reason})
            if sig.action != "BUY":
                continue
            if not regime_ok:
                self.rejections.append(f"{date} {symbol}: {regime_note}")
                signals[-1] = {"symbol": symbol, "action": "HOLD",
                               "reason": f"entry blocked — {regime_note}"}
                continue
            fill_price, slip = self.executor.quote(
                symbol, closes[symbol], liquidity.get(symbol), sig.size_usd
            )
            verdict = self.risk.check_order(
                symbol, sig.size_usd, equity,
                len(self.portfolio.positions), self.day_index, slip,
            )
            if not verdict.allowed:
                self.rejections.append(f"{date} {symbol}: {verdict.reason}")
                signals[-1] = {"symbol": symbol, "action": "HOLD",
                               "reason": f"risk rejected — {verdict.reason}"}
                continue
            deployed = self.portfolio.deployed_usd(closes)
            dep_verdict = self.risk.check_deployed(
                equity, deployed + sig.size_usd
            )
            if not dep_verdict.allowed:
                self.rejections.append(f"{date} {symbol}: {dep_verdict.reason}")
                signals[-1] = {"symbol": symbol, "action": "HOLD",
                               "reason": f"risk rejected — {dep_verdict.reason}"}
                continue
            fill = self.executor.execute_buy(
                symbol, closes[symbol], liquidity.get(symbol), sig.size_usd
            )
            stop = self._atr_stop(symbol, fill.fill_price)
            self.portfolio.open_position(
                symbol, fill.qty, fill.fill_price, fill.fee_usd,
                self.day_index, date, stop,
            )
            self.risk.record_fill(fill.notional_usd)
            fills.append({"symbol": symbol, "side": "BUY",
                          "qty": round(fill.qty, 6),
                          "price": round(fill.fill_price, 6),
                          "notional_usd": round(fill.notional_usd, 2),
                          "reason": sig.reason})

        equity = self.portfolio.equity(closes)
        self.equity_curve.append(equity)
        record = {
            "type": "cycle",
            "date": date,
            "day": self.day_index,
            "prices": {s: round(p, 6) for s, p in closes.items()},
            "regime": regime_note,
            "signals": signals,
            "fills": fills,
            "equity_usd": round(equity, 2),
            "cash_usd": round(self.portfolio.cash_usd, 2),
            "open_positions": sorted(self.portfolio.positions),
        }
        self._record(record)
        return record

    def stats(self) -> dict:
        from .report import max_drawdown, sharpe_like

        prices = {}
        curve = self.equity_curve
        rets = [b / a - 1.0 for a, b in zip(curve, curve[1:]) if a > 0]
        summary = self.portfolio.summary(
            {s: (self.history[s][-1] if self.history[s] else 0.0)
             for s in self.mandate.symbols}
        )
        start = self.mandate.starting_capital_usd
        end = curve[-1] if curve else start
        return {
            **summary,
            "start_usd": start,
            "end_usd": round(end, 2),
            "total_return_pct": round((end / start - 1.0) * 100, 2),
            "max_drawdown_pct": round(max_drawdown(curve) * 100, 2),
            "sharpe_like": (
                round(sharpe_like(rets), 2) if sharpe_like(rets) is not None else None
            ),
            "days": len(curve),
            "rejections": len(self.rejections),
        }
