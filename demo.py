#!/usr/bin/env python3
"""One-command demo — produces the evidence pack for the submission.

Runs:
  1. the 90-day backtest (real historical data, deterministic), and
  2. one live paper-trading cycle against real market prices right now.

Writes out/demo-report.md, out/backtest-*, out/demo-cycle.json.
No funds, no keys, no accounts needed.

Usage: python3 demo.py [--out out]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backtest import run_backtest
from agent.config import load_mandate
from agent.engine import DailyEngine
from agent.journal import Journal
from agent.market import get_prices, validate_mint


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the demo evidence pack.")
    parser.add_argument("--out", default="out", help="output directory")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    mandate = load_mandate()
    print(f"== {mandate.name} v{mandate.version} — demo (paper) ==")

    # 1. backtest
    stats = run_backtest("data/prices_90d.csv", args.out)
    print(f"backtest: ${stats['start_usd']:,.2f} -> ${stats['end_usd']:,.2f} "
          f"({stats['total_return_pct']:+.2f}%), max DD {stats['max_drawdown_pct']:.2f}%")

    # 2. mint validation (proves the mandate points at real tokens)
    mint_lines = []
    for symbol, asset in mandate.universe.items():
        ok, detail = validate_mint(symbol, asset.mint)
        mint_lines.append(f"- {symbol} `{asset.mint}`: "
                          f"{'OK' if ok else 'FAIL'} — {detail}")
        print(f"  mint {symbol}: {'OK' if ok else 'FAIL'}")

    # 3. one live paper cycle
    journal = Journal(os.path.join(args.out, "journal.jsonl"))
    engine = DailyEngine(mandate, journal=journal)
    import csv

    with open("data/prices_90d.csv", "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            for symbol in mandate.symbols:
                engine.history[symbol].append(float(row[symbol]))
            engine.dates.append(row["date"])
    engine.day_index = len(engine.dates) - 1

    quotes, errors = get_prices(mandate.universe)
    closes = {s: q.price_usd for s, q in quotes.items()}
    liquidity = {s: q.liquidity_usd for s, q in quotes.items()}
    sources = {s: q.source for s, q in quotes.items()}
    date = time.strftime("%Y-%m-%d", time.gmtime())
    record = engine.step(date, closes, liquidity)
    with open(os.path.join(args.out, "demo-cycle.json"), "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, sort_keys=True)
    print(f"live cycle {date}: equity ${record['equity_usd']:,.2f}, "
          f"fills {len(record['fills'])}, prices from {sources}")
    for err in errors:
        print(f"  [market] {err}")

    # 4. demo report
    lines = [
        f"# Demo Report — {mandate.name}",
        "",
        f"Generated: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. "
        "Paper mode only — no real funds, no keys.",
        "",
        "## 1. Backtest (90 days, real data)",
        "",
        f"- Period: 2026-09-04 → 2026-12-02 (90 days)",
        f"- Start: ${stats['start_usd']:,.2f} → End: **${stats['end_usd']:,.2f}** "
        f"({stats['total_return_pct']:+.2f}%)",
        f"- Max drawdown: {stats['max_drawdown_pct']:.2f}% | "
        f"Trades closed: {stats['total_trades']} "
        f"(win rate {stats['win_rate']:.0%}) | "
        f"Fees (simulated): ${stats['total_fees_usd']:,.2f}",
        "",
        "![Backtest equity](backtest-equity.svg)",
        "",
        "## 2. Live paper cycle (just now)",
        "",
        f"- Date: {date}",
        "- Live prices: " + ", ".join(
            f"{s} ${quotes[s].price_usd:.6g} ({sources[s]})"
            for s in sorted(quotes)
        ),
        f"- Regime: {record['regime']}",
        f"- Equity after cycle: ${record['equity_usd']:,.2f} "
        f"(cash ${record['cash_usd']:,.2f}, open {record['open_positions']})",
        f"- Fills this cycle: {len(record['fills'])}",
    ]
    for fill in record["fills"]:
        lines.append(f"  - {fill['side']} {fill['symbol']} {fill['qty']} @ ${fill['price']}")
    lines += [
        "",
        "## 3. Mandate mint validation",
        "",
        *mint_lines,
        "",
        "## 4. How to reproduce",
        "",
        "```bash",
        "python3 -m unittest discover -s tests -v   # unit tests",
        "python3 backtest.py                        # deterministic backtest",
        "python3 demo.py                            # this report, live prices",
        "python3 run.py --once                      # one live paper cycle",
        "```",
        "",
        "Full journal: journal.jsonl, backtest-journal.jsonl",
        "",
    ]
    with open(os.path.join(args.out, "demo-report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"report: {os.path.join(args.out, 'demo-report.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
