# Demo Report — Vegapunk Capital Agent — Mandate v1

Generated: 2026-12-02 12:20 UTC. Paper mode only — no real funds, no keys.

## 1. Backtest (90 days, real data)

- Period: 2026-09-04 → 2026-12-02 (90 days)
- Start: $1,000.00 → End: **$1,066.89** (+6.69%)
- Max drawdown: -1.03% | Trades closed: 4 (win rate 50%) | Fees (simulated): $3.61

![Backtest equity](backtest-equity.svg)

## 2. Live paper cycle (just now)

- Date: 2026-12-02
- Live prices: BONK $2.18e-06 (dexscreener), ORCA $1.25 (dexscreener), RAY $1.38 (dexscreener), SOL $72.56 (dexscreener)
- Regime: regime BEAR: SOL 72.56 < SMA30 77.21 — new entries blocked
- Equity after cycle: $1,000.00 (cash $1,000.00, open [])
- Fills this cycle: 0

## 3. Mandate mint validation

- BONK `DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263`: OK — mint resolves to BONK (30 pairs)
- ORCA `orcaEKTdK7LKz57vaAYr9QeNsVEPfiu6QeMU1kektZE`: OK — mint resolves to ORCA (30 pairs)
- RAY `4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R`: OK — mint resolves to RAY (30 pairs)
- SOL `So11111111111111111111111111111111111111112`: OK — mint resolves to SOL (30 pairs)

## 4. How to reproduce

```bash
python3 -m unittest discover -s tests -v   # unit tests
python3 backtest.py                        # deterministic backtest
python3 demo.py                            # this report, live prices
python3 run.py --once                      # one live paper cycle
```

Full journal: journal.jsonl, backtest-journal.jsonl
