"""Unit tests for the capital agent. Stdlib unittest, no network, fast.

Run: python3 -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.config import MandateError, load_mandate  # noqa: E402
from agent.engine import DailyEngine  # noqa: E402
from agent.executor import PaperExecutor, assert_live_is_disabled  # noqa: E402
from agent.journal import Journal  # noqa: E402
from agent.market import _pick_best_pair, price_from_dexscreener  # noqa: E402
from agent.portfolio import Portfolio  # noqa: E402
from agent.risk import RiskEngine  # noqa: E402
from agent.strategy import Strategy, atr, momentum, realized_vol, sma  # noqa: E402


def _mandate():
    return load_mandate()


def _rising(n=40, start=100.0, step=1.0):
    return [start + step * i for i in range(n)]


def _falling(n=40, start=140.0, step=-1.0):
    return [start + step * i for i in range(n)]


class TestIndicators(unittest.TestCase):
    def test_sma(self):
        self.assertAlmostEqual(sma([1, 2, 3, 4, 5], 3), 4.0)
        self.assertIsNone(sma([1, 2], 3))
        self.assertIsNone(sma([1, 2, 3], 0))

    def test_momentum(self):
        self.assertAlmostEqual(momentum(_rising(20, 100, 1), 14), 14 / 105, places=4)
        self.assertIsNone(momentum([100.0] * 5, 14))

    def test_realized_vol_flat_series_is_zero(self):
        self.assertAlmostEqual(realized_vol([100.0] * 20, 14), 0.0)

    def test_atr(self):
        self.assertAlmostEqual(atr([100, 101, 102, 103, 104, 105], 5), 1.0)


class TestStrategy(unittest.TestCase):
    def test_buy_on_uptrend(self):
        strat = Strategy(_mandate())
        closes = _rising(40, 100, 1.0)
        sig = strat.evaluate("SOL", closes, 139.0, 1000.0, 0.30, None, 39)
        self.assertEqual(sig.action, "BUY")
        self.assertGreater(sig.size_usd, 0)

    def test_no_buy_in_downtrend(self):
        strat = Strategy(_mandate())
        closes = _falling(40, 140, -1.0)
        sig = strat.evaluate("SOL", closes, 101.0, 1000.0, 0.30, None, 39)
        self.assertEqual(sig.action, "HOLD")

    def test_regime_bear_blocks_entries(self):
        strat = Strategy(_mandate())
        closes = {"SOL": _falling(40, 140, -1.0)}
        ok, note = strat.regime_ok(closes)
        self.assertFalse(ok)
        self.assertIn("BEAR", note)

    def test_regime_bull_allows_entries(self):
        strat = Strategy(_mandate())
        closes = {"SOL": _rising(40, 100, 1.0)}
        ok, _ = strat.regime_ok(closes)
        self.assertTrue(ok)

    def test_exit_on_take_profit(self):
        strat = Strategy(_mandate())
        closes = _rising(40, 100, 1.0)
        position = {"entry_price": 100.0, "entry_day": 30, "stop_price": 90.0}
        sig = strat.evaluate("SOL", closes, 139.0, 1000.0, 0.30, position, 39)
        self.assertEqual(sig.action, "SELL")
        self.assertIn("take-profit", sig.reason)

    def test_exit_on_trailing_stop(self):
        strat = Strategy(_mandate())
        closes = _rising(40, 100, 1.0)
        position = {"entry_price": 120.0, "entry_day": 35, "stop_price": 135.0}
        sig = strat.evaluate("SOL", closes, 130.0, 1000.0, 0.30, position, 39)
        self.assertEqual(sig.action, "SELL")
        self.assertIn("stop", sig.reason)

    def test_size_respects_max_weight(self):
        strat = Strategy(_mandate())
        size = strat.size_position(1000.0, 100.0, 2.0, 0.30)
        self.assertLessEqual(size, 300.0)
        self.assertGreater(size, 0)


class TestRisk(unittest.TestCase):
    def test_max_order_rejected(self):
        risk = RiskEngine(_mandate())
        verdict = risk.check_order("SOL", 999999.0, 1000.0, 0, 50, 0.001)
        self.assertFalse(verdict.allowed)
        self.assertIn("max order", verdict.reason)

    def test_drawdown_halt(self):
        risk = RiskEngine(_mandate())
        risk.new_day("2026-12-02", 1000.0)
        verdict = risk.check_order("SOL", 100.0, 850.0, 0, 50, 0.001)
        self.assertFalse(verdict.allowed)
        self.assertIn("drawdown halt", verdict.reason)

    def test_cooldown_after_two_losses(self):
        risk = RiskEngine(_mandate())
        risk.record_close(-10.0, "SOL", 10)
        risk.record_close(-5.0, "RAY", 11)
        verdict = risk.check_order("BONK", 50.0, 1000.0, 0, 12, 0.001)
        self.assertFalse(verdict.allowed)
        self.assertIn("cooldown", verdict.reason)

    def test_anti_wash_reentry(self):
        risk = RiskEngine(_mandate())
        risk.record_close(10.0, "SOL", 20)
        verdict = risk.check_order("SOL", 50.0, 1000.0, 0, 20, 0.001)
        self.assertFalse(verdict.allowed)
        self.assertIn("anti-wash", verdict.reason)

    def test_daily_cap(self):
        risk = RiskEngine(_mandate())
        risk.new_day("2026-12-02", 1000.0)
        risk.record_fill(580.0)
        verdict = risk.check_order("SOL", 50.0, 1000.0, 0, 50, 0.001)
        self.assertFalse(verdict.allowed)
        self.assertIn("daily spend cap", verdict.reason)

    def test_max_positions(self):
        risk = RiskEngine(_mandate())
        verdict = risk.check_order("SOL", 50.0, 1000.0, 3, 50, 0.001)
        self.assertFalse(verdict.allowed)
        self.assertIn("max positions", verdict.reason)

    def test_slippage_cap(self):
        risk = RiskEngine(_mandate())
        verdict = risk.check_order("SOL", 50.0, 1000.0, 0, 50, 0.05)
        self.assertFalse(verdict.allowed)
        self.assertIn("slippage", verdict.reason)

    def test_clean_order_approved(self):
        risk = RiskEngine(_mandate())
        risk.new_day("2026-12-02", 1000.0)
        verdict = risk.check_order("SOL", 100.0, 1000.0, 0, 50, 0.001)
        self.assertTrue(verdict.allowed)


class TestPortfolio(unittest.TestCase):
    def test_buy_and_sell_math(self):
        pf = Portfolio(cash_usd=1000.0)
        pf.open_position("SOL", 2.0, 100.0, 0.5, 1, "2026-12-01", 90.0)
        self.assertAlmostEqual(pf.cash_usd, 1000.0 - 200.0 - 0.5)
        self.assertAlmostEqual(pf.equity({"SOL": 100.0}), 999.5)
        trade = pf.close_position("SOL", 110.0, 0.55, 2, "2026-12-02", "tp")
        self.assertAlmostEqual(trade.pnl_usd, 220.0 - 200.0 - 0.55, places=2)
        # cash after buy 799.50, plus 220.00 proceeds, minus 0.55 fee
        self.assertAlmostEqual(pf.cash_usd, 799.5 + 220.0 - 0.55)

    def test_insufficient_cash_raises(self):
        pf = Portfolio(cash_usd=10.0)
        with self.assertRaises(ValueError):
            pf.open_position("SOL", 1.0, 100.0, 0.0, 1, "2026-12-01", 90.0)


class TestExecutor(unittest.TestCase):
    def test_buy_fill_includes_fee_and_slippage(self):
        ex = PaperExecutor(_mandate())
        fill = ex.execute_buy("SOL", 100.0, 1_000_000.0, 100.0)
        self.assertGreater(fill.fill_price, 100.0)  # slippage pushes buy up
        self.assertAlmostEqual(fill.fee_usd, 100.0 * 0.0025)
        self.assertGreater(fill.qty, 0)

    def test_bigger_order_slips_more(self):
        ex = PaperExecutor(_mandate())
        small = ex.estimate_slippage(10.0, 1_000_000.0)
        big = ex.estimate_slippage(10_000.0, 1_000_000.0)
        self.assertGreater(big, small)

    def test_live_is_disabled(self):
        with self.assertRaises(RuntimeError):
            assert_live_is_disabled()


class TestJournal(unittest.TestCase):
    def test_append_and_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "j.jsonl")
            j = Journal(path)
            j.append({"type": "cycle", "n": 1})
            j.append({"type": "cycle", "n": 2})
            rows = j.read_all()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["n"], 2)
            self.assertIn("ts", rows[0])


class TestConfig(unittest.TestCase):
    def test_mandate_loads(self):
        m = _mandate()
        self.assertEqual(m.mode, "paper")
        self.assertEqual(sorted(m.universe), ["BONK", "ORCA", "RAY", "SOL"])

    def test_bad_mandate_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "mandate.json")
            with open(path, "w") as fh:
                json.dump({"mode": "live", "starting_capital_usd": 100,
                           "universe": {}}, fh)
            with self.assertRaises(MandateError):
                load_mandate(path)


class TestMarketParsing(unittest.TestCase):
    def test_dexscreener_pair_pick(self):
        pairs = [
            {"quoteToken": {"symbol": "USDC"}, "priceUsd": "1.5",
             "liquidity": {"usd": 100}, "priceChange": {"h24": 2.0}},
            {"quoteToken": {"symbol": "SOL"}, "priceUsd": "1.4",
             "liquidity": {"usd": 999999}, "priceChange": {"h24": 1.0}},
        ]
        # Highest liquidity wins among USDC/USDT/SOL-quoted pairs.
        best = _pick_best_pair(pairs)
        self.assertEqual(best["quoteToken"]["symbol"], "SOL")

    def test_dexscreener_no_pair_raises(self):
        import agent.market as market

        orig = market._get_json
        market._get_json = lambda url, timeout=15, retries=2: {"pairs": []}
        try:
            with self.assertRaises(Exception):
                price_from_dexscreener("XXX", "mintxxx")
        finally:
            market._get_json = orig


class TestEngineDeterminism(unittest.TestCase):
    def test_backtest_replay_is_deterministic(self):
        import csv

        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        data_path = os.path.join(root, "data", "prices_90d.csv")
        if not os.path.exists(data_path):
            self.skipTest("historical data not present")

        def run_once():
            eng = DailyEngine(_mandate())
            with open(data_path) as fh:
                for row in csv.DictReader(fh):
                    eng.step(row["date"],
                             {s: float(row[s]) for s in ("SOL", "BONK", "RAY", "ORCA")})
            return eng.stats(), eng.equity_curve

        stats1, curve1 = run_once()
        stats2, curve2 = run_once()
        self.assertEqual(stats1, stats2)
        self.assertEqual(curve1, curve2)
        self.assertEqual(len(curve1), 90)


if __name__ == "__main__":
    unittest.main()
