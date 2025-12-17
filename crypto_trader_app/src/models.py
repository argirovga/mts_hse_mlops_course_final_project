from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

from .utils import to_native

try:
    import joblib  # type: ignore
except ImportError:  # pragma: no cover - runtime only
    joblib = None


class ModelLoadError(Exception):
    pass


def load_models(path: Path) -> Dict[str, object]:
    if joblib is None:
        raise ModelLoadError("joblib не установлен")
    if not path.exists():
        raise ModelLoadError(f"Файл с весами не найден: {path}")
    try:
        return joblib.load(path)
    except Exception as exc:  # pragma: no cover - runtime only
        raise ModelLoadError(f"Не удалось загрузить модели: {exc}") from exc


def predict_latest(models: Dict[str, object], df_latest: pd.DataFrame, feats: List[str]) -> List[Dict]:
    results = []
    for _, row in df_latest.iterrows():
        sym = row["symbol"]
        model = models.get(sym)
        if model is None:
            continue
        X = row[feats].to_frame().T
        proba = model.predict_proba(X)[0]
        pred_class = int(np.argmax(proba))
        ts = pd.to_datetime(row["timestamp"], unit="ms", utc=True)
        results.append(
            {
                "symbol": sym,
                "ts": ts,
                "close": float(row["close"]),
                "pred_class": pred_class,
                "proba": [to_native(p) for p in proba],
                "features": {k: float(row[k]) for k in feats if pd.notna(row[k])},
            }
        )
    return results
