import json
from typing import Dict, List, Optional

import pandas as pd

from .utils import to_native

try:
    from kafka import KafkaProducer  # type: ignore
except ImportError:  # pragma: no cover - runtime only
    KafkaProducer = None


class KafkaUnavailable(Exception):
    pass


def get_producer(bootstrap_servers: str) -> Optional[KafkaProducer]:
    if KafkaProducer is None:
        raise KafkaUnavailable("kafka-python не установлен")
    servers = [s.strip() for s in bootstrap_servers.split(",") if s.strip()]
    if not servers:
        raise KafkaUnavailable("bootstrap_servers пуст")
    try:
        return KafkaProducer(
            bootstrap_servers=servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            linger_ms=10,
        )
    except Exception as exc:  # pragma: no cover - runtime only
        raise KafkaUnavailable(f"Kafka недоступна: {exc}") from exc


def publish_raw(producer: Optional[KafkaProducer], df_raw: pd.DataFrame, topic: str) -> None:
    if producer is None or df_raw.empty:
        return
    for rec in df_raw.to_dict(orient="records"):
        payload = {k: to_native(v) for k, v in rec.items()}
        payload["datetime"] = pd.to_datetime(rec["timestamp"], unit="ms", utc=True).isoformat()
        producer.send(topic, payload)
    producer.flush()


def publish_predictions(
    producer: Optional[KafkaProducer],
    predictions: List[Dict],
    topic: str,
    label_names: Dict[int, str],
) -> None:
    if producer is None:
        return
    for pred in predictions:
        payload = {
            "symbol": pred["symbol"],
            "ts": pred["ts"].isoformat(),
            "close": pred["close"],
            "pred_class": pred["pred_class"],
            "pred_label": label_names.get(pred["pred_class"], str(pred["pred_class"])),
            "proba_down": pred["proba"][0],
            "proba_side": pred["proba"][1],
            "proba_up": pred["proba"][2],
        }
        producer.send(topic, payload)
    producer.flush()
