import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent


LABEL_NAMES = {0: "DOWN", 1: "SIDE", 2: "UP"}


@dataclass
class Settings:
    symbols: List[str] = field(
        default_factory=lambda: ["BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT"]
    )
    timeframe: str = os.getenv("TIMEFRAME", "5m")
    fetch_limit: int = int(os.getenv("FETCH_LIMIT", "320"))  # 320 * 5m ≈ 26h
    auto_refresh_secs: int = int(os.getenv("AUTO_REFRESH_SECS", "300"))

    kafka_bootstrap: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    kafka_topic_raw: str = os.getenv("KAFKA_TOPIC_RAW", "ohlcv_raw")
    kafka_topic_pred: str = os.getenv("KAFKA_TOPIC_PRED", "predictions")

    pg_db: str = os.getenv("POSTGRES_DB", "crypto")
    pg_user: str = os.getenv("POSTGRES_USER", "postgres")
    pg_password: str = os.getenv("POSTGRES_PASSWORD", "postgres")
    pg_host: str = os.getenv("POSTGRES_HOST", "postgres")
    pg_port: int = int(os.getenv("POSTGRES_PORT", "5432"))

    model_path: Path = Path(
        os.getenv(
            "MODEL_PATH",
            REPO_ROOT / "concept_modeling" / "data" / "model_weights" / "models_hgb_by_symbol.joblib",
        )
    )

    @property
    def pg_config(self):
        return {
            "dbname": self.pg_db,
            "user": self.pg_user,
            "password": self.pg_password,
            "host": self.pg_host,
            "port": self.pg_port,
        }
