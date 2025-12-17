import pandas as pd
import streamlit as st
import altair as alt

from src import data as data_mod
from src import features
from src import kafka_io, models, postgres_io
from src.config import LABEL_NAMES, Settings


st.set_page_config(page_title="Crypto Trader – HGB", layout="wide")


def html_auto_refresh(enabled: bool, seconds: int) -> None:
    if not enabled:
        return
    ms = max(seconds, 5) * 1000
    st.markdown(
        f"<script>setTimeout(() => window.location.reload(), {ms});</script>",
        unsafe_allow_html=True,
    )


def render_sidebar(
    models_loaded: bool,
    producer_ok: bool,
    pg_ok: bool,
    settings: Settings,
) -> None:
    st.sidebar.header("Сервисы")
    st.sidebar.markdown(f"**Модели**: {'OK' if models_loaded else 'нет'}")
    st.sidebar.markdown(f"**Kafka**: {'OK' if producer_ok else 'нет'} → {settings.kafka_bootstrap}")
    st.sidebar.markdown(
        f"**Postgres**: {'OK' if pg_ok else 'нет'} → "
        f"{settings.pg_host}:{settings.pg_port}/{settings.pg_db}"
    )
    st.sidebar.markdown(f"**Таймфрейм**: {settings.timeframe}, лимит свечей: {settings.fetch_limit}")
    st.sidebar.markdown(f"**Топики**: raw='{settings.kafka_topic_raw}', pred='{settings.kafka_topic_pred}'")
    st.sidebar.markdown(f"**Модели**: {settings.model_path}")


def render_predictions(predictions) -> None:
    if not predictions:
        st.info("Пока нет предсказаний.")
        return
    table = []
    for p in predictions:
        table.append(
            {
                "symbol": p["symbol"],
                "timestamp": p["ts"].strftime("%Y-%m-%d %H:%M:%S"),
                "close": round(p["close"], 4),
                "label": LABEL_NAMES.get(p["pred_class"], p["pred_class"]),
                "proba_down": round(p["proba"][0], 3),
                "proba_side": round(p["proba"][1], 3),
                "proba_up": round(p["proba"][2], 3),
            }
        )
    st.dataframe(pd.DataFrame(table).set_index("symbol"))


def render_charts(df_raw: pd.DataFrame, predictions) -> None:
    if df_raw is None or df_raw.empty or not predictions:
        st.info("Нет данных для графиков.")
        return

    arrow = {0: "⬇️", 1: "➡️", 2: "⬆️"}
    color = {0: "#e74c3c", 1: "#95a5a6", 2: "#27ae60"}

    st.subheader("Графики и сигнал по каждому тикеру")
    for pred in predictions:
        sym = pred["symbol"]
        label = LABEL_NAMES.get(pred["pred_class"], pred["pred_class"])
        sym_df = df_raw[df_raw["symbol"] == sym].copy()
        if sym_df.empty:
            continue
        sym_df["datetime"] = pd.to_datetime(sym_df["timestamp"], unit="ms", utc=True)
        sym_df = sym_df.sort_values("datetime").tail(200)

        last_close = sym_df.iloc[-1]["close"]
        last_dt = sym_df.iloc[-1]["datetime"]
        future_dt = last_dt + pd.Timedelta(minutes=5)

        base = (
            alt.Chart(sym_df)
            .mark_line(color="#bdc3c7")
            .encode(x="datetime:T", y="close:Q")
        )
        highlight_df = pd.DataFrame(
            {"datetime": [last_dt, future_dt], "close": [last_close, last_close]}
        )
        highlight = (
            alt.Chart(highlight_df)
            .mark_line(color=color[pred["pred_class"]], strokeWidth=3)
            .encode(x="datetime:T", y="close:Q")
        )
        point = (
            alt.Chart(pd.DataFrame([{"datetime": last_dt, "close": last_close}]))
            .mark_point(color=color[pred["pred_class"]], size=80)
            .encode(x="datetime:T", y="close:Q")
        )

        chart = (base + highlight + point).properties(height=180)
        st.markdown(f"**{sym}** — {arrow[pred['pred_class']]} {label}")
        st.altair_chart(chart, use_container_width=True)


def main() -> None:
    settings = Settings()
    st.title("📈 Crypto Trader — HistGradientBoosting")
    st.caption("Автоинференс каждые 5 минут или по кнопке обновления. Данные → Kafka → Postgres.")

    auto_refresh = st.sidebar.checkbox("Автообновление каждые 5 минут", value=True)
    manual_refresh = st.sidebar.button("Обновить сейчас")
    html_auto_refresh(auto_refresh, settings.auto_refresh_secs)

    try:
        models_by_symbol = models.load_models(settings.model_path)
        models_loaded = True
    except models.ModelLoadError as exc:
        st.error(str(exc))
        models_by_symbol = {}
        models_loaded = False

    try:
        exchange = data_mod.get_exchange()
    except data_mod.ExchangeUnavailable as exc:
        st.error(str(exc))
        exchange = None

    try:
        producer = kafka_io.get_producer(settings.kafka_bootstrap)
        producer_ok = True
    except kafka_io.KafkaUnavailable as exc:
        st.warning(str(exc))
        producer = None
        producer_ok = False

    try:
        pg_conn = postgres_io.get_pg_conn(settings.pg_config)
        pg_ok = True
    except postgres_io.PostgresUnavailable as exc:
        st.warning(str(exc))
        pg_conn = None
        pg_ok = False

    render_sidebar(models_loaded, producer_ok, pg_ok, settings)

    if not models_by_symbol or exchange is None:
        st.stop()

    run_reason = "ручное обновление" if manual_refresh else "автообновление"
    st.markdown(f"*Режим запуска: {run_reason}*")

    with st.spinner("Собираю данные, считаю фичи и предсказываю..."):
        df_raw = data_mod.collect_market_data(
            settings.symbols,
            exchange,
            timeframe=settings.timeframe,
            limit=settings.fetch_limit,
        )
        postgres_io.save_raw_ohlcv(pg_conn, df_raw)
        kafka_io.publish_raw(producer, df_raw, topic=settings.kafka_topic_raw)
        df_latest, feats = features.prepare_latest_frame(df_raw)
        predictions = models.predict_latest(models_by_symbol, df_latest, feats)
        kafka_io.publish_predictions(producer, predictions, topic=settings.kafka_topic_pred, label_names=LABEL_NAMES)
        postgres_io.save_predictions(pg_conn, predictions)

    st.subheader("Актуальные предсказания")
    render_predictions(predictions)

    st.subheader("История (Postgres, последние 50)")
    history_df = postgres_io.fetch_history(pg_conn, limit=50)
    if history_df.empty:
        st.info("Таблица с историей пока пуста или недоступна.")
    else:
        history_df["pred_label"] = history_df["pred_class"].map(LABEL_NAMES)
        st.dataframe(history_df)

    render_charts(df_raw, predictions)

    st.caption("Предсказания: 0=DOWN, 1=SIDE, 2=UP")


if __name__ == "__main__":
    main()
