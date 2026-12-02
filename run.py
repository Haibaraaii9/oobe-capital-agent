#!/usr/bin/env python3
"""Autonomous paper-trading loop — sense, decide, act, journal, repeat.

Default mode is paper trading against LIVE market data (DexScreener/Jupiter/
CoinGecko, free, no keys). The agent warms up on the bundled 90-day history,
then runs one decision cycle per poll interval.

  python3 run.py --once            # a single live paper cycle (demo)
  python3 run.py --cycles 12       # 12 cycles, one per poll interval (default 300s)

Live trading is disabled by design: `python3 run.py --live` refuses with an
explanation. Real funds only move when the owner funds a wallet and signs
through Steve Capital.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent.config import load_mandate
from agent.engine import DailyEngine
from agent.executor import assert_live_is_disabled
from agent.journal import Journal
from agent.market import fetch_history, get_prices, validate_mint


def warmup(engine: DailyEngine, data_path: str, days: int = 90) -> int:
    """Seed history from the bundled CSV, or live from CoinGecko as fallback."""
    if os.path.exists(data_path):
        import csv

        with open(data_path, "r", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)
        for row in rows:
            for symbol in engine.mandate.symbols:
                engine.history[symbol].append(float(row[symbol]))
            engine.dates.append(row["date"])
        return len(rows)
    loaded = 0
    for symbol in engine.mandate.symbols:
        closes = fetch_history(symbol, days=days)
        engine.history[symbol] = [p for _, p in closes]
        loaded = max(loaded, len(closes))
    return loaded


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the capital agent (paper).")
    parser.add_argument("--once", action="store_true",
                        help="run a single decision cycle and exit")
    parser.add_argument("--cycles", type=int, default=12,
                        help="cycles to run (default 12)")
    parser.add_argument("--interval", type=int, default=0,
                        help="seconds between cycles (default: mandate poll interval)")
    parser.add_argument("--live", action="store_true",
                        help="request live trading (refused by design)")
    parser.add_argument("--validate-mints", action="store_true",
                        help="verify mandate mints against DexScreener first")
    parser.add_argument("--out", default="out", help="output directory")
    parser.add_argument("--data", default="data/prices_90d.csv",
                        help="history CSV for warmup")
    args = parser.parse_args()

    if args.live:
        assert_live_is_disabled()

    mandate = load_mandate()
    interval = args.interval or int(mandate.execution.get("poll_interval_sec", 300))
    print(f"{mandate.name} v{mandate.version} — mode: paper")
    print(f"universe: {', '.join(mandate.symbols)} | "
          f"capital: ${mandate.starting_capital_usd:,.2f} (notional)")

    if args.validate_mints:
        for symbol, asset in mandate.universe.items():
            ok, detail = validate_mint(symbol, asset.mint)
            print(f"  mint {symbol}: {'OK' if ok else 'FAIL'} — {detail}")
            if not ok:
                print("  WARNING: mint validation failed; "
                      "check mandate.json before trusting prices.")

    journal = Journal(os.path.join(args.out, "journal.jsonl"))
    engine = DailyEngine(mandate, journal=journal)
    bars = warmup(engine, args.data)
    print(f"warmup: {bars} bars per asset "
          f"(need {engine.strategy.warmup_bars()} for signals)")
    engine.day_index = len(engine.dates) - 1

    cycles = 1 if args.once else max(1, args.cycles)
    for cycle in range(cycles):
        quotes, errors = get_prices(mandate.universe)
        for err in errors:
            print(f"  [market] {err}")
        if not quotes:
            print("no prices from any source — skipping cycle")
            if cycle < cycles - 1:
                time.sleep(interval)
            continue
        closes = {s: q.price_usd for s, q in quotes.items()}
        liquidity = {s: q.liquidity_usd for s, q in quotes.items()}
        date = time.strftime("%Y-%m-%d", time.gmtime())
        record = engine.step(date, closes, liquidity)
        print(f"cycle {cycle + 1}/{cycles} {date} "
              f"equity ${record['equity_usd']:,.2f} "
              f"cash ${record['cash_usd']:,.2f} "
              f"open {record['open_positions']}")
        for fill in record["fills"]:
            print(f"  FILL {fill['side']} {fill['symbol']} {fill['qty']} "
                  f"@ ${fill['price']} — {fill.get('reason', '')}")
        for sig in record["signals"]:
            if sig["action"] != "HOLD":
                print(f"  signal {sig['symbol']}: {sig['action']} — {sig['reason']}")
        if cycle < cycles - 1:
            time.sleep(interval)
    print(f"journal: {os.path.join(args.out, 'journal.jsonl')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
