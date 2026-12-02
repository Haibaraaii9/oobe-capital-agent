"""Market data — free public sources only, no API keys, no accounts.

Fallback chain (first success wins, every failure is logged):
  1. DexScreener  (api.dexscreener.com) — price + liquidity per mint
  2. Jupiter Price API v3 lite (lite-api.jup.ag) — aggregated USD price
  3. CoinGecko simple price (api.coingecko.com) — last resort

Historical closes come from CoinGecko market_chart (free tier) and are cached
to data/prices_90d.csv at build time; the live loop never depends on history
fetching succeeding.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

DEXSCREENER_TOKEN_URL = "https://api.dexscreener.com/latest/dex/tokens/{mint}"
JUPITER_PRICE_URL = "https://lite-api.jup.ag/price/v3?ids={mints}"
COINGECKO_SIMPLE_URL = (
    "https://api.coingecko.com/api/v3/simple/price?ids={ids}&vs_currencies=usd"
    "&include_24hr_change=true"
)
COINGECKO_CHART_URL = (
    "https://api.coingecko.com/api/v3/coins/{coin}/market_chart"
    "?vs_currency=usd&days={days}&interval=daily"
)

# CoinGecko ids for the mandate universe (verified live 2 Dec 2026).
COINGECKO_IDS = {"SOL": "solana", "BONK": "bonk", "RAY": "raydium", "ORCA": "orca"}

USER_AGENT = "vegapunk-capital-agent/1.0 (+https://github.com/Haibaraaii9)"


@dataclass
class Quote:
    symbol: str
    price_usd: float
    change_24h_pct: float | None
    liquidity_usd: float | None
    source: str


class MarketError(RuntimeError):
    pass


def _get_json(url: str, timeout: int = 15, retries: int = 2) -> dict:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise MarketError(f"HTTP {resp.status} from {url}")
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, MarketError) as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
    raise MarketError(f"GET {url} failed after {retries + 1} tries: {last_exc}")


def _pick_best_pair(pairs: list[dict]) -> dict | None:
    """Pick the highest-liquidity USDC-quoted pair for a token."""
    best = None
    best_liq = -1.0
    for pair in pairs or []:
        quote = (pair.get("quoteToken") or {}).get("symbol", "")
        if quote not in ("USDC", "USDT", "SOL"):
            continue
        liq = float((pair.get("liquidity") or {}).get("usd", 0) or 0)
        if liq > best_liq:
            best_liq = liq
            best = pair
    return best


def price_from_dexscreener(symbol: str, mint: str, timeout: int = 15) -> Quote:
    data = _get_json(DEXSCREENER_TOKEN_URL.format(mint=mint), timeout=timeout)
    pair = _pick_best_pair(data.get("pairs"))
    if pair is None:
        raise MarketError(f"DexScreener: no USDC pair for {symbol} ({mint})")
    price = float(pair.get("priceUsd") or 0)
    if price <= 0:
        raise MarketError(f"DexScreener: bad price for {symbol}: {pair.get('priceUsd')!r}")
    liq = pair.get("liquidity") or {}
    return Quote(
        symbol=symbol,
        price_usd=price,
        change_24h_pct=float((pair.get("priceChange") or {}).get("h24") or 0) or None,
        liquidity_usd=float(liq.get("usd") or 0) or None,
        source="dexscreener",
    )


def price_from_jupiter(mints: dict[str, str], timeout: int = 15) -> dict[str, Quote]:
    """Batch price lookup via Jupiter lite. Returns {symbol: Quote}."""
    ids = ",".join(mints.values())
    data = _get_json(JUPITER_PRICE_URL.format(mints=ids), timeout=timeout)
    out: dict[str, Quote] = {}
    for symbol, mint in mints.items():
        entry = data.get(mint)
        if not entry:
            continue
        price = float(entry.get("usdPrice") or 0)
        if price <= 0:
            continue
        out[symbol] = Quote(
            symbol=symbol,
            price_usd=price,
            change_24h_pct=float(entry.get("priceChange24h") or 0) * 100 or None,
            liquidity_usd=float(entry.get("liquidity") or 0) or None,
            source="jupiter_lite",
        )
    if not out:
        raise MarketError("Jupiter lite: no prices returned")
    return out


def price_from_coingecko(symbols: list[str], timeout: int = 15) -> dict[str, Quote]:
    ids = ",".join(COINGECKO_IDS[s] for s in symbols if s in COINGECKO_IDS)
    if not ids:
        raise MarketError("CoinGecko: no known ids for requested symbols")
    data = _get_json(COINGECKO_SIMPLE_URL.format(ids=ids), timeout=timeout)
    out: dict[str, Quote] = {}
    for symbol in symbols:
        coin = COINGECKO_IDS.get(symbol)
        entry = data.get(coin) if coin else None
        if not entry or float(entry.get("usd") or 0) <= 0:
            continue
        out[symbol] = Quote(
            symbol=symbol,
            price_usd=float(entry["usd"]),
            change_24h_pct=float(entry.get("usd_24h_change") or 0) or None,
            liquidity_usd=None,
            source="coingecko",
        )
    if not out:
        raise MarketError("CoinGecko: no prices returned")
    return out


def get_prices(universe: dict, timeout: int = 15) -> tuple[dict[str, Quote], list[str]]:
    """Fetch live prices for every asset in the universe.

    Returns (quotes, errors). Tries DexScreener per asset first, then Jupiter
    lite as a batch, then CoinGecko as a batch. An asset is only missing if
    all three sources fail for it.
    """
    quotes: dict[str, Quote] = {}
    errors: list[str] = []
    missing = dict(universe)  # symbol -> Asset

    for symbol, asset in universe.items():
        try:
            quotes[symbol] = price_from_dexscreener(symbol, asset.mint, timeout=timeout)
            del missing[symbol]
        except MarketError as exc:
            errors.append(f"dexscreener {symbol}: {exc}")

    if missing:
        try:
            batch = price_from_jupiter({s: a.mint for s, a in missing.items()}, timeout=timeout)
            for symbol, quote in batch.items():
                quotes[symbol] = quote
                del missing[symbol]
        except MarketError as exc:
            errors.append(f"jupiter_lite: {exc}")

    if missing:
        try:
            batch = price_from_coingecko(sorted(missing), timeout=timeout)
            for symbol, quote in batch.items():
                quotes[symbol] = quote
                del missing[symbol]
        except MarketError as exc:
            errors.append(f"coingecko: {exc}")

    for symbol in missing:
        errors.append(f"{symbol}: all price sources failed")
    return quotes, errors


def validate_mint(symbol: str, mint: str, timeout: int = 15) -> tuple[bool, str]:
    """Check a mandate mint against DexScreener: does the token exist and does
    its symbol match? Returns (ok, detail). Never raises."""
    try:
        data = _get_json(DEXSCREENER_TOKEN_URL.format(mint=mint), timeout=timeout)
        pairs = data.get("pairs") or []
        if not pairs:
            return False, f"no pairs found for mint {mint}"
        seen = {(p.get("baseToken") or {}).get("symbol", "") for p in pairs}
        seen_upper = {s.upper() for s in seen}
        if symbol.upper() in seen_upper:
            return True, f"mint resolves to {symbol} ({len(pairs)} pairs)"
        return False, f"mint resolves to {sorted(seen)}, expected {symbol}"
    except MarketError as exc:
        return False, f"validation request failed: {exc}"


def fetch_history(symbol: str, days: int = 90, timeout: int = 30) -> list[tuple[str, float]]:
    """Daily (date, close) history from CoinGecko. Used to refresh data files,
    not by the live loop."""
    coin = COINGECKO_IDS.get(symbol)
    if not coin:
        raise MarketError(f"no CoinGecko id for {symbol}")
    data = _get_json(
        COINGECKO_CHART_URL.format(coin=coin, days=days), timeout=timeout
    )
    out: list[tuple[str, float]] = []
    for ts_ms, price in data.get("prices", []):
        date = time.strftime("%Y-%m-%d", time.gmtime(ts_ms // 1000))
        if price and price > 0:
            out.append((date, float(price)))
    out.sort()
    return out
