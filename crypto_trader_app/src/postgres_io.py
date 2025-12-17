import json
from typing import Dict, List, Optional

import pandas as pd

try:
    import psycopg2  # type: ignore
except ImportError:  # pragma: no cover - runtime only
    psycopg2 = None


class PostgresUnavailable(Exception):
    pass


def ensure_tables(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS predictions (
                id SERIAL PRIMARY KEY,
                symbol TEXT NOT NULL,
                ts TIMESTAMPTZ NOT NULL,
                close NUMERIC,
                pred_class INT NOT NULL,
                proba_down DOUBLE PRECISION,
                proba_side DOUBLE PRECISION,
                proba_up DOUBLE PRECISION,
                features JSONB,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE(symbol, ts)
            );
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_predictions_symbol_ts ON predictions(symbol, ts DESC);")

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS ohlcv_raw (
                id SERIAL PRIMARY KEY,
                symbol TEXT NOT NULL,
                ts TIMESTAMPTZ NOT NULL,
                open NUMERIC,
                high NUMERIC,
                low NUMERIC,
                close NUMERIC,
                volume NUMERIC,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE(symbol, ts)
            );
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_ohlcv_symbol_ts ON ohlcv_raw(symbol, ts DESC);")


def get_pg_conn(pg_config: Dict) -> Optional[object]:
    if psycopg2 is None:
        raise PostgresUnavailable("psycopg2 не установлен")
    try:
        conn = psycopg2.connect(**pg_config)
        conn.autocommit = True
        ensure_tables(conn)
        return conn
    except Exception as exc:  # pragma: no cover - runtime only
        raise PostgresUnavailable(f"Postgres недоступен: {exc}") from exc


def save_predictions(conn, predictions: List[Dict]) -> None:
    if conn is None or not predictions:
        return
    rows = [
        (
            p["symbol"],
            p["ts"],
            p["close"],
            p["pred_class"],
            p["proba"][0],
            p["proba"][1],
            p["proba"][2],
            json.dumps(p["features"]),
        )
        for p in predictions
    ]
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO predictions (
                symbol, ts, close, pred_class,
                proba_down, proba_side, proba_up, features
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (symbol, ts) DO NOTHING;
            """,
            rows,
        )


def save_raw_ohlcv(conn, df_raw: pd.DataFrame) -> None:
    if conn is None or df_raw.empty:
        return
    rows = [
        (
            row["symbol"],
            pd.to_datetime(row["timestamp"], unit="ms", utc=True),
            float(row["open"]),
            float(row["high"]),
            float(row["low"]),
            float(row["close"]),
            float(row["volume"]),
        )
        for _, row in df_raw.iterrows()
    ]
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO ohlcv_raw (symbol, ts, open, high, low, close, volume)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (symbol, ts) DO NOTHING;
            """,
            rows,
        )


def fetch_history(conn, limit: int = 50) -> pd.DataFrame:
    if conn is None:
        return pd.DataFrame()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT symbol, ts, close, pred_class, proba_down, proba_side, proba_up
            FROM predictions
            ORDER BY ts DESC
            LIMIT %s;
            """,
            (limit,),
        )
        rows = cur.fetchall()
    hist = pd.DataFrame(
        rows,
        columns=["symbol", "ts", "close", "pred_class", "proba_down", "proba_side", "proba_up"],
    )
    if hist.empty:
        return hist
    hist["ts"] = pd.to_datetime(hist["ts"])
    return hist
