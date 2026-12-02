"""Risk engine — the guardrails that stand between a signal and an order.

Every proposed order passes through `check_order`. A rejection names its
reason; rejections are journaled, never silently swallowed. The engine is
pure: it holds no market state, only mandate limits and the portfolio's
running counters (peak equity, daily spend, loss streak, last-exit days).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Verdict:
    allowed: bool
    reason: str


@dataclass
class RiskState:
    peak_equity: float = 0.0
    spent_today_usd: float = 0.0
    current_day: str = ""
    consecutive_losses: int = 0
    cooldown_until_day: int = -1
    last_exit_day: dict[str, int] = field(default_factory=dict)
    halted: bool = False


class RiskEngine:
    def __init__(self, mandate) -> None:
        self.mandate = mandate
        self.state = RiskState(peak_equity=mandate.starting_capital_usd)

    # --- daily bookkeeping -------------------------------------------------
    def new_day(self, day_label: str, equity: float) -> None:
        if day_label != self.state.current_day:
            self.state.current_day = day_label
            self.state.spent_today_usd = 0.0
        if equity > self.state.peak_equity:
            self.state.peak_equity = equity

    def record_fill(self, notional_usd: float) -> None:
        self.state.spent_today_usd += notional_usd

    def record_close(self, pnl_usd: float, symbol: str, day_index: int) -> None:
        self.state.last_exit_day[symbol] = day_index
        if pnl_usd < 0:
            self.state.consecutive_losses += 1
            if self.state.consecutive_losses >= int(
                self.mandate.risk["cooldown_after_losses"]
            ):
                self.state.cooldown_until_day = day_index + int(
                    self.mandate.risk["cooldown_days"]
                )
        else:
            self.state.consecutive_losses = 0

    # --- the gate ----------------------------------------------------------
    def drawdown_pct(self, equity: float) -> float:
        peak = self.state.peak_equity
        if peak <= 0:
            return 0.0
        return max(0.0, 1.0 - equity / peak)

    def check_order(self, symbol: str, notional_usd: float, equity: float,
                    open_positions: int, day_index: int,
                    slippage_pct: float) -> Verdict:
        """Approve or reject a BUY. Checks run cheapest-first."""
        m = self.mandate
        if self.state.halted:
            return Verdict(False, "risk engine halted (manual)")
        dd = self.drawdown_pct(equity)
        if dd >= float(m.risk["max_drawdown_halt_pct"]):
            return Verdict(
                False,
                f"drawdown halt: equity -{dd:.1%} from peak "
                f"(limit {float(m.risk['max_drawdown_halt_pct']):.0%})",
            )
        if day_index <= self.state.cooldown_until_day:
            return Verdict(
                False,
                f"cooldown after {self.state.consecutive_losses} losses "
                f"until day {self.state.cooldown_until_day}",
            )
        last_exit = self.state.last_exit_day.get(symbol)
        if last_exit is not None and day_index - last_exit < int(
            m.risk["min_reentry_days"]
        ):
            return Verdict(
                False,
                f"anti-wash: {symbol} exited day {last_exit}, "
                f"re-entry blocked for {m.risk['min_reentry_days']}d",
            )
        if open_positions >= int(m.strategy["max_positions"]):
            return Verdict(
                False,
                f"max positions reached ({open_positions}/{m.strategy['max_positions']})",
            )
        if notional_usd > float(m.risk["max_order_usd"]):
            return Verdict(
                False,
                f"order ${notional_usd:,.2f} exceeds max order "
                f"${float(m.risk['max_order_usd']):,.2f}",
            )
        if self.state.spent_today_usd + notional_usd > float(
            m.risk["daily_spend_cap_usd"]
        ):
            return Verdict(
                False,
                f"daily spend cap: ${self.state.spent_today_usd:,.2f} spent + "
                f"${notional_usd:,.2f} > ${float(m.risk['daily_spend_cap_usd']):,.2f}",
            )
        if slippage_pct > float(m.risk["max_slippage_pct"]):
            return Verdict(
                False,
                f"slippage {slippage_pct:.2%} exceeds cap "
                f"{float(m.risk['max_slippage_pct']):.2%}",
            )
        return Verdict(True, "approved")

    def check_deployed(self, equity: float, deployed_usd: float) -> Verdict:
        """Cap total capital at risk."""
        limit = equity * float(self.mandate.risk["max_deployed_pct"])
        if deployed_usd > limit:
            return Verdict(
                False,
                f"deployed ${deployed_usd:,.2f} exceeds "
                f"{float(self.mandate.risk['max_deployed_pct']):.0%} of equity "
                f"(${limit:,.2f})",
            )
        return Verdict(True, "deployed within limit")
