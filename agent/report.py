"""Reporting — markdown report, equity CSV, and an SVG equity curve.

Stdlib only. The SVG chart is drawn by hand (no matplotlib) so reports render
anywhere, including directly in the GitHub README.
"""

from __future__ import annotations

import math
import os


def max_drawdown(equity_curve: list[float]) -> float:
    peak = 0.0
    worst = 0.0
    for value in equity_curve:
        peak = max(peak, value)
        if peak > 0:
            worst = min(worst, value / peak - 1.0)
    return worst


def sharpe_like(daily_returns: list[float]) -> float | None:
    if len(daily_returns) < 10:
        return None
    mean = sum(daily_returns) / len(daily_returns)
    var = sum((r - mean) ** 2 for r in daily_returns) / len(daily_returns)
    sd = math.sqrt(var)
    if sd == 0:
        return None
    return (mean / sd) * math.sqrt(365.0)


def equity_svg(dates: list[str], equity: list[float], width: int = 720,
               height: int = 260) -> str:
    """Minimal SVG line chart of the equity curve with a start-value baseline."""
    if not equity:
        return ""
    lo = min(equity)
    hi = max(equity)
    span = (hi - lo) or 1.0
    pad_l, pad_r, pad_t, pad_b = 56, 12, 14, 24
    inner_w = width - pad_l - pad_r
    inner_h = height - pad_t - pad_b
    n = len(equity)

    def x(i: int) -> float:
        return pad_l + inner_w * (i / max(1, n - 1))

    def y(v: float) -> float:
        return pad_t + inner_h * (1.0 - (v - lo) / span)

    points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(equity))
    start = equity[0]
    baseline_y = y(start)
    color = "#16a34a" if equity[-1] >= start else "#dc2626"
    labels = ""
    for frac, val in ((0.0, hi), (0.5, (hi + lo) / 2), (1.0, lo)):
        yy = pad_t + inner_h * frac
        labels += (
            f'<text x="{pad_l - 6}" y="{yy + 4}" font-size="11" '
            f'text-anchor="end" fill="#666">${val:,.0f}</text>'
        )
    first = dates[0] if dates else ""
    last = dates[-1] if dates else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="sans-serif">'
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>'
        f'<line x1="{pad_l}" y1="{baseline_y:.1f}" x2="{width - pad_r}" '
        f'y2="{baseline_y:.1f}" stroke="#999" stroke-dasharray="4 4"/>'
        f'<polyline points="{points}" fill="none" stroke="{color}" '
        f'stroke-width="2"/>'
        f'{labels}'
        f'<text x="{pad_l}" y="{height - 6}" font-size="11" fill="#666">{first}</text>'
        f'<text x="{width - pad_r}" y="{height - 6}" font-size="11" '
        f'text-anchor="end" fill="#666">{last}</text>'
        f"</svg>"
    )


def write_equity_csv(path: str, dates: list[str], equity: list[float]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("date,equity_usd\n")
        for date, value in zip(dates, equity):
            fh.write(f"{date},{value:.2f}\n")


def write_equity_svg(path: str, dates: list[str], equity: list[float]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(equity_svg(dates, equity))
