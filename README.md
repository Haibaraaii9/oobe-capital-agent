# Vegapunk Capital Agent

An autonomous capital agent for Solana — mandate-driven, risk-guarded, and
**paper-first**: it trades against live market data with notional capital,
writes every decision to an append-only journal, and never moves real funds.

Built for the [OOBE Protocol / Superteam Earn bounty](https://superteam.fun/earn/listing/build-an-autonomous-capital-agent-on-solana-and-compete-for-dollar500-in-rewards/)
— *"Build an Autonomous Capital Agent on Solana & Compete for $500 in Rewards"*.
The agent is designed to operate as a **Steve Capital** agent: the same
mandate and decision journal plug into Steve Capital, where the owner funds
the wallet, sets the limits, and signs every transaction
("Steve prepares, you sign" — keys never leave the owner's browser).

## What it does

```
[ live prices: DexScreener → Jupiter lite → CoinGecko ]
                        │
                        ▼
[ Strategy: dual-SMA trend + momentum + volatility filter + SOL regime guard ]
                        │
                        ▼
[ Risk engine: max order, daily cap, max positions, drawdown halt,
  cooldown after losses, anti-wash re-entry block, slippage cap ]
                        │
                        ▼
[ Paper executor: simulated fills with fee + slippage model ]
                        │
                        ▼
[ Portfolio ledger + append-only decision journal + reports ]
```

- **Mandate-driven** — every limit lives in `mandate.json` (universe, sizing,
  risk caps). Change the mandate, not the code.
- **Real strategy, not a stub** — dual-SMA trend (10/30), 14-day momentum,
  volatility filter, SOL regime guard, volatility-targeted sizing (1% risk
  per trade), trailing ATR stops, take-profit, max-hold exits.
- **Real backtest** — 90 days of real CoinGecko daily closes (4 Sep – 2 Dec
  2026) for SOL, BONK, RAY, ORCA. Deterministic: same CSV, same report.
- **Verified live** — the demo pulls real prices from free public APIs and
  validates every mandate mint against DexScreener.
- **Auditable** — every cycle is journaled (`out/journal.jsonl`) with prices,
  signals, risk verdicts, fills, and equity. Rejections are counted, not hidden.
- **Zero dependencies** — Python 3.10+ stdlib only. No `pip install`, no keys,
  no accounts.

## Quickstart

```bash
python3 -m unittest discover -s tests -v   # unit tests
python3 backtest.py                        # 90-day backtest (deterministic)
python3 demo.py                            # backtest + one live paper cycle
python3 run.py --once                      # one live paper cycle
python3 run.py --cycles 12                 # 12 cycles, one per poll interval
```

No setup, no environment variables, no wallet. Paper mode needs nothing.

## The mandate

`mandate.json` (v1) — $1,000 notional capital:

| Asset | Max weight | Role |
|-------|-----------|------|
| SOL   | 30% | Universe + regime asset |
| RAY   | 20% | Solana DeFi |
| ORCA  | 20% | Solana DeFi |
| BONK  | 15% | High-beta satellite |
| USDC  | —   | Cash |

Risk limits: max order $300, daily spend cap $600, max 3 open positions,
max 60% deployed, 10% drawdown halt, cooldown 2 days after 2 consecutive
losses, no re-entry within 1 day of an exit (anti-wash), slippage cap 1%,
fee 0.25% per simulated swap.

## Safety — read this before anything else

- **Paper only.** This repository contains no live-trading code path.
  `python3 run.py --live` refuses with an explanation. There is no
  environment variable that enables live trading.
- **No keys.** The agent never asks for, reads, or stores a seed phrase,
  private key, or keypair. Live execution belongs to Steve Capital, where
  the owner reviews an unsigned transaction preview and signs locally.
- **No real funds.** The $1,000 is notional. Nothing here can move money,
  by design.

## Architecture

```
oobe-capital-agent/
├── mandate.json            # the agent's constitution (limits, universe)
├── agent/
│   ├── config.py           # mandate loading + strict validation
│   ├── market.py           # free price sources + fallback chain + mint checks
│   ├── strategy.py         # signals, sizing, exits
│   ├── risk.py             # guardrail engine (the gate before every order)
│   ├── portfolio.py        # paper ledger (cash, positions, trades)
│   ├── executor.py         # simulated fills (fee + slippage model)
│   ├── engine.py           # one decision cycle (shared by backtest + live)
│   ├── journal.py          # append-only JSONL decision log
│   └── report.py           # markdown + equity CSV + SVG chart (stdlib)
├── backtest.py             # 90-day replay on real historical data
├── run.py                  # autonomous live paper loop
├── demo.py                 # one-command evidence pack
├── data/prices_90d.csv     # real daily closes (CoinGecko, 4 Sep – 2 Dec 2026)
└── tests/test_agent.py     # unit tests (no network)
```

## Evidence

Run `python3 demo.py` to regenerate `out/`:

- `backtest-report.md` — 90-day results, every trade, honest notes
- `backtest-equity.svg` — equity curve
- `demo-report.md` — backtest + live paper cycle + mint validation
- `journal.jsonl` / `backtest-journal.jsonl` — full decision audit trail

## Roadmap to a funded Steve Capital deployment

1. Owner creates an agent at [Steve Capital](https://steve.oobeprotocol.ai)
   (browser, non-custodial wallet — keys stay local).
2. Owner funds the agent wallet (≥ 20 USDC for Arena eligibility) and sets
   the same limits as `mandate.json` (spending caps, mandates, permissions).
3. This agent's decision journal is exported and its signals executed through
   Steve Capital, where each value-moving action shows a preview for the
   owner to sign. Arena XP accrues from verified on-chain activity.
4. Live execution code is a separate, audited step — intentionally not in
   this repository.

## License

MIT. See [LICENSE](LICENSE).
