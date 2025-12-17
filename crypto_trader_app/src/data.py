from typing import List

import pandas as pd

try:
    import ccxt  # type: ignore
except ImportError:  # pragma: no cover - runtime only
    ccxt = None


class ExchangeUnavailable(Exception):
    pass


def get_exchange():
    if ccxt is None:
        raise ExchangeUnavailable("ccxt не установлен")
    try:
        return ccxt.binance({"enableRateLimit": True})
    except Exception as exc:  # pragma: no cover - runtime only
        raise ExchangeUnavailable(f"Ошибка инициализации Binance: {exc}") from exc


def fetch_recent_ohlcv(symbol: str, exchange, timeframe: str, limit: int) -> pd.DataFrame:
    raw = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df["symbol"] = symbol
    return df


def collect_market_data(symbols: List[str], exchange, timeframe: str, limit: int) -> pd.DataFrame:
    frames = []
    for sym in symbols:
        df = fetch_recent_ohlcv(sym, exchange, timeframe=timeframe, limit=limit)
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)
