from typing import List, Tuple

import numpy as np
import pandas as pd


def add_rsi(group: pd.DataFrame, period: int = 14) -> pd.Series:
    close = group["close"]
    delta = close.diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    roll_up = up.ewm(alpha=1 / period, adjust=False).mean()
    roll_down = down.ewm(alpha=1 / period, adjust=False).mean()
    rs = roll_up / (roll_down + 1e-12)
    return 100 - (100 / (1 + rs))


def make_features(df_in: pd.DataFrame) -> pd.DataFrame:
    df = df_in.copy().sort_values(["symbol", "timestamp"]).reset_index(drop=True)

    df["log_close"] = np.log(df["close"].astype(float))
    df["logret_1m"] = df.groupby("symbol")["log_close"].diff()

    df["hl_range"] = (df["high"] - df["low"]).astype(float)
    df["body"] = (df["close"] - df["open"]).astype(float)
    df["upper_wick"] = (df["high"] - df[["open", "close"]].max(axis=1)).astype(float)
    df["lower_wick"] = (df[["open", "close"]].min(axis=1) - df["low"]).astype(float)
    df["body_pct"] = df["body"] / (df["open"].replace(0, np.nan))

    df["log_vol"] = np.log1p(df["volume"].astype(float))

    for lag in [1, 2, 3, 5, 10, 15]:
        df[f"logret_lag_{lag}"] = df.groupby("symbol")["logret_1m"].shift(lag)

    for w in [5, 15, 60]:
        g = df.groupby("symbol")["logret_1m"]
        df[f"roll_mean_ret_{w}"] = g.rolling(w).mean().reset_index(level=0, drop=True)
        df[f"roll_std_ret_{w}"] = g.rolling(w).std().reset_index(level=0, drop=True)
        df[f"roll_min_ret_{w}"] = g.rolling(w).min().reset_index(level=0, drop=True)
        df[f"roll_max_ret_{w}"] = g.rolling(w).max().reset_index(level=0, drop=True)

        gv = df.groupby("symbol")["log_vol"]
        df[f"roll_mean_vol_{w}"] = gv.rolling(w).mean().reset_index(level=0, drop=True)
        df[f"roll_std_vol_{w}"] = gv.rolling(w).std().reset_index(level=0, drop=True)

    df["rsi_14"] = df.groupby("symbol", group_keys=False).apply(add_rsi, period=14)

    close = df.groupby("symbol")["close"]
    ema12 = close.transform(lambda s: s.ewm(span=12, adjust=False).mean())
    ema26 = close.transform(lambda s: s.ewm(span=26, adjust=False).mean())
    df["ema12"] = ema12
    df["ema26"] = ema26
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df.groupby("symbol")["macd"].transform(lambda s: s.ewm(span=9, adjust=False).mean())
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    ma20 = close.transform(lambda s: s.rolling(20).mean())
    sd20 = close.transform(lambda s: s.rolling(20).std())
    df["bb_ma20"] = ma20
    df["bb_up"] = ma20 + 2 * sd20
    df["bb_dn"] = ma20 - 2 * sd20
    df["bb_pos"] = (df["close"] - df["bb_dn"]) / (df["bb_up"] - df["bb_dn"] + 1e-12)

    dt = df["datetime"]
    df["minute_of_day"] = (dt.dt.hour * 60 + dt.dt.minute).astype(int)
    df["day_of_week"] = dt.dt.dayofweek.astype(int)

    return df


def feature_columns(df_feat: pd.DataFrame) -> List[str]:
    drop_cols = {"future_close", "ret_5m", "y"}
    cols = [
        c
        for c in df_feat.columns
        if c not in drop_cols
        and c not in ["symbol", "datetime", "timestamp"]
        and pd.api.types.is_numeric_dtype(df_feat[c])
    ]
    return cols


def prepare_latest_frame(df_raw: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    if df_raw.empty:
        return pd.DataFrame(), []
    df_feat = make_features(df_raw)
    feats = feature_columns(df_feat)
    clean = df_feat.dropna(subset=feats).reset_index(drop=True)
    latest = clean.sort_values("timestamp").groupby("symbol").tail(1).reset_index(drop=True)
    return latest, feats
