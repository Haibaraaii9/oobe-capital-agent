# Submission Pack — OOBE "Build an Autonomous Capital Agent on Solana"

Bounty: https://superteam.fun/earn/listing/build-an-autonomous-capital-agent-on-solana-and-compete-for-dollar500-in-rewards/
Deadline: 24 Dec 2026 22:59:59 UTC · Prize pool: $500 USDC (Main 250 + MultiHopper 125 + Ace 125)

## What is being submitted

A complete, working autonomous capital agent — not a stub:

- **Repo:** `<GitHub repo URL — paste after pushing this directory>`
  (public repo, MIT license, Python stdlib-only, zero dependencies)
- **What it is:** mandate-driven capital agent for Solana. Dual-SMA trend +
  momentum + volatility filter + SOL regime guard, volatility-targeted sizing,
  trailing ATR stops, take-profit, max-hold exits. Full risk engine (max
  order, daily cap, drawdown halt, cooldown, anti-wash). Paper executor with
  fee + slippage model. Append-only decision journal.
- **Evidence (regenerate with `python3 demo.py`):**
  - `out/demo-report.md` — backtest + live paper cycle + mint validation
  - `out/backtest-report.md` — 90-day backtest on real CoinGecko closes
  - `out/backtest-equity.svg` — equity curve
  - `out/journal.jsonl` — full decision audit trail
- **How to verify (no setup):** `python3 -m unittest discover -s tests -v`,
  then `python3 demo.py`. No keys, no accounts, no funds needed.

## Suggested submission text (paste into the Superteam form)

> Vegapunk Capital Agent — an autonomous, mandate-driven capital agent for
> Solana (Python, stdlib-only, paper-first).
>
> Repo: <repo URL>
>
> Strategy: dual-SMA trend + 14d momentum + volatility filter + SOL regime
> guard; volatility-targeted sizing (1% risk/trade); trailing ATR stops,
> take-profit, max-hold exits. Risk engine enforces max order $300, daily
> cap $600, max 3 positions, 10% drawdown halt, cooldowns, anti-wash.
>
> Evidence: 90-day backtest on real market data (see out/backtest-report.md)
> + live paper cycle against real DexScreener/Jupiter prices
> (see out/demo-report.md). Full decision journal in out/journal.jsonl.
>
> The agent is paper-first by design: it never holds keys and never moves
> funds. It is built to operate as a Steve Capital agent — the same mandate
> and decision journal plug into Steve Capital, where the owner funds the
> wallet, sets the limits, and signs every transaction.

## Honest eligibility note (do NOT hide this from the sponsor)

This submission is code + verifiable paper-trading evidence. At the time of
submission the agent wallet is **not funded** and no on-chain Arena activity
has been generated, because funding (≥ 20 USDC) requires real capital and
the listing also asks for X posts — both are out of scope for this entry.
The agent is ready to be deployed to Steve Capital as soon as the owner
funds the wallet: the mandate, risk limits, and decision log map 1:1 to
Steve Capital's mandates and signing flow.

## Checklist before submitting

- [ ] `python3 -m unittest discover -s tests -v` — all green
- [ ] `python3 demo.py` — reports regenerated, numbers current
- [ ] Push this directory to a public GitHub repo
- [ ] Paste the repo URL + the text above into the Superteam Earn form
- [ ] No X post is included (per the submitter's rules); the submission
      stands on the code and the evidence alone
