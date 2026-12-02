# Backtest Report — Vegapunk Capital Agent — Mandate v1

Period: 2026-09-04 → 2026-12-02 (90 days, warmup 30 bars). Starting capital: $1,000.00 (paper).
Universe: BONK, ORCA, RAY, SOL + USDC cash.

## Results

- End equity: **$1,066.89** (+6.69% total return)
- Max drawdown: **-1.03%**
- Trades closed: 4 (wins 2, losses 2, win rate 50%)
- Sharpe-like (daily, annualised): 2.77
- Fees paid (simulated): $3.61
- Risk rejections logged: 10
- Open positions at end: 0

## Trades

- 2026-10-03 BUY ORCA 85.2816 @ $1.75409 ($149.59, fee $0.37) — entry
- 2026-10-03 BUY RAY 64.4713 @ $1.92858 ($124.34, fee $0.31) — entry
- 2026-10-03 BUY SOL 2.52343 @ $118.886 ($300.00, fee $0.75) — entry
- 2026-10-06 SELL ORCA 85.2816 @ $2.41338 ($205.82, fee $0.51, pnl $+55.71) — take-profit +25%, pnl +37.9%
- 2026-10-07 BUY ORCA 34.9014 @ $3.21675 ($112.27, fee $0.28) — entry
- 2026-10-08 SELL ORCA 34.9014 @ $2.84921 ($99.44, fee $0.25, pnl $-13.08) — trailing stop hit at 2.909, pnl -11.3%
- 2026-10-08 SELL RAY 64.4713 @ $2.46419 ($158.87, fee $0.40, pnl $+34.13) — take-profit +25%, pnl +28.0%
- 2026-10-08 SELL SOL 2.52343 @ $115.939 ($292.57, fee $0.73, pnl $-8.17) — trailing stop hit at 117.8, pnl -2.2%

## Honest notes

- This is a 90-day backtest on four assets in a mixed market (SOL -30% over the window). It is evidence the engine works, not a promise of future returns.
- Simulated fills use live-price quotes + a fee (0.25%) and slippage model; real execution would differ.
- Rejections are counted, not hidden: see backtest-journal.jsonl.

![Equity curve](backtest-equity.svg)
