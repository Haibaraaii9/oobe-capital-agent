#!/usr/bin/env python3
"""Backtest the mandate against real historical prices.

Replays data/prices_90d.csv (real CoinGecko daily closes, 4 Sep – 2 Dec 2026)
through the exact same DailyEngine the live loop uses. Deterministic: the
same CSV always produces the same report, byte for byte.

Usage:
    python3 backtest.py [--out out]
"""

from __future__ import annotations

import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent.config import load_mandate
from agent.engine import DailyEngine
from agent.journal import Journal
from agent.report import write_equity_csv, write_equity_svg


def load_prices(path: str) -> tuple[list[str], list[dict[str, float]]]:
    dates: list[str] = []
    rows: list[dict[str, float]] = []
    with open(path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        symbols = [f for f in reader.fieldnames or [] if f != "date"]
        for row in reader:
            dates.append(row["date"])
            rows.append({s: float(row[s]) for s in symbols})
    return dates, rows


def run_backtest(data_path: str, out_dir: str) -> dict:
    mandate = load_mandate()
    dates, rows = load_prices(data_path)
    journal = Journal(os.path.join(out_dir, "backtest-journal.jsonl"))
    engine = DailyEngine(mandate, journal=journal)
    for date, closes in zip(dates, rows):
        engine.step(date, closes)
    stats = engine.stats()
    write_equity_csv(os.path.join(out_dir, "backtest-equity.csv"),
                     engine.dates, engine.equity_curve)
    write_equity_svg(os.path.join(out_dir, "backtest-equity.svg"),
                     engine.dates, engine.equity_curve)

    lines = [
        f"# Backtest Report — {mandate.name}",
        "",
        f"Period: {dates[0]} → {dates[-1]} ({len(dates)} days, "
        f"warmup {engine.strategy.warmup_bars()} bars). "
        f"Starting capital: ${mandate.starting_capital_usd:,.2f} (paper).",
        f"Universe: {', '.join(mandate.symbols)} + {mandate.cash_symbol} cash.",
        "",
        "## Results",
        "",
        f"- End equity: **${stats['end_usd']:,.2f}** "
        f"({stats['total_return_pct']:+.2f}% total return)",
        f"- Max drawdown: **{stats['max_drawdown_pct']:.2f}%**",
        f"- Trades closed: {stats['total_trades']} "
        f"(wins {stats['wins']}, losses {stats['losses']}, "
        f"win rate {stats['win_rate']:.0%})",
        f"- Sharpe-like (daily, annualised): {stats['sharpe_like']}",
        f"- Fees paid (simulated): ${stats['total_fees_usd']:,.2f}",
        f"- Risk rejections logged: {stats['rejections']}",
        f"- Open positions at end: {stats['open_positions']}",
        "",
        "## Trades",
        "",
    ]
    for trade in engine.portfolio.trades:
        pnl = f", pnl ${trade.pnl_usd:+,.2f}" if trade.pnl_usd is not None else ""
        lines.append(
            f"- {trade.date} {trade.side} {trade.symbol} "
            f"{trade.qty:.6g} @ ${trade.price:.6g} "
            f"(${trade.notional_usd:,.2f}, fee ${trade.fee_usd:.2f}{pnl}) — {trade.reason}"
        )
    if not engine.portfolio.trades:
        lines.append("- (no trades — every signal was filtered by trend, "
                     "momentum, volatility, regime, or risk guards)")
    lines += [
        "",
        "## Honest notes",
        "",
        "- This is a 90-day backtest on four assets in a mixed market "
        "(SOL -30% over the window). It is evidence the engine works, not a "
        "promise of future returns.",
        "- Simulated fills use live-price quotes + a fee (0.25%) and slippage "
        "model; real execution would differ.",
        "- Rejections are counted, not hidden: see backtest-journal.jsonl.",
        "",
        "![Equity curve](backtest-equity.svg)",
        "",
    ]
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "backtest-report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Backtest the capital agent.")
    parser.add_argument("--out", default="out", help="output directory")
    parser.add_argument("--data", default="data/prices_90d.csv",
                        help="historical prices CSV")
    args = parser.parse_args()
    stats = run_backtest(args.data, args.out)
    print(f"backtest: {stats['days']} days, "
          f"${stats['start_usd']:,.2f} -> ${stats['end_usd']:,.2f} "
          f"({stats['total_return_pct']:+.2f}%), "
          f"max DD {stats['max_drawdown_pct']:.2f}%, "
          f"{stats['total_trades']} closed trades, "
          f"win rate {stats['win_rate']:.0%}")
    print(f"report: {os.path.join(args.out, 'backtest-report.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
