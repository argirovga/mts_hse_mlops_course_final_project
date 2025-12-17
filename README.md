# Crypto Trader ML Ops
### by Аргиров Георгий и Тимофей Сухопаров

ML‑сервис, который раз в 5 минут собирает 5m‑свечи с Binance (через ccxt), считает техфичи как в ноутбуке `concept_modeling`, прогоняет HistGradientBoostingClassifier по каждому тикеру и складывает сырые данные/предсказания в Postgres. Kafka используется как шина для сырых свечей и предсказаний, dbt — как шедулер ETL витрин/фичей.

## Бизнес-ценность (one-pager кратко)
- Решаем задачу раннего сигнала по топ‑крипто (BTC/ETH/BNB/SOL/XRP) на 5m интервале, чтобы трейдер мог быстрее реагировать на UP/DOWN движение (3‑классовая классификация).
- Данные: Binance OHLCV 5m, на лету обогащаем тех. индикаторами (лого‑доходности, волатильность, Bollinger, MACD и пр.).
- Модель: per‑symbol HistGradientBoostingClassifier, обученная оффлайн, веса в `concept_modeling/data/model_weights/models_hgb_by_symbol.joblib`.
- Метрики/сквозная задержка: сбор+инференс < ~3–4 c на 5 тикеров; через Kafka/PG можно масштабировать и мониторить.
- Формат: web‑дашборд Streamlit + топики Kafka + витрины dbt в Postgres. Можно вынести этот текст в PDF/Notion как one‑pager, мы это сделали просто в отдельной маркдауне, но основное написано уже тут.

## Архитектура (контур)
```
ccxt (Binance) --> Streamlit app --> Kafka (ohlcv_raw, predictions) --> Postgres (ohlcv_raw, predictions)
Postgres <-- dbt (каждые 5 мин: ohlcv_features, prediction_summary)
```

## Компоненты
- Streamlit UI: `crypto_trader_app/app.py` — ручной/авто рефреш, вывод предсказаний и истории из PG.
- Модули: `crypto_trader_app/src/data.py` (ccxt), `features.py` (фичи), `models.py` (joblib + predict), `kafka_io.py`, `postgres_io.py`, `config.py`.
- Kafka: топики `ohlcv_raw` (сырые свечи) и `predictions` (результаты инференса).
- Postgres: таблицы `ohlcv_raw`, `predictions` + витрины dbt `ohlcv_features`, `prediction_summary`.
- dbt шедулер: сервис в docker-compose, каждые 5 минут `dbt build` (фичи/витрины) поверх Postgres.
- Модели: веса в `concept_modeling/data/model_weights/models_hgb_by_symbol.joblib`.

## Быстрый старт (Docker)
1) Требуется Docker + docker-compose.  
2) Запуск: `docker compose up --build` (могут вылетать ворнинги от пандас или разного рода варнинги от кафки, например, `crypto_trader_ml_ops_project-dbt-1 exited with code 2` но это *НЕ ЯВЛЯЕТСЯ ОШИБКАМИ* просто откройте стримлит приложение когда увидете лог о том что приложение можно открыть от `crypto_trader_ml_ops_project-app-1`).  
3) UI: http://localhost:8501  
4) Kafka: PLAINTEXT на `localhost:9092` (топики создаются автоматически).  
5) Postgres: `localhost:5432`, db `crypto`, пользователь/пароль `postgres/postgres`.  
6) dbt: контейнер `dbt` каждые 5 минут гоняет `dbt build` (фичи/витрины); вручную — `docker compose run --rm dbt dbt build --profiles-dir /dbt --target dev`.

## Локальный режим (без Docker)
```
pip install -r crypto_trader_app/requirements.txt
export KAFKA_BOOTSTRAP_SERVERS=localhost:9092
export POSTGRES_HOST=localhost
streamlit run crypto_trader_app/app.py
```
Перед запуском убедитесь, что Kafka и Postgres подняты (можно из compose).

## Переменные среды (основные)
- `TIMEFRAME` (по умолчанию 5m), `FETCH_LIMIT` (320), `AUTO_REFRESH_SECS` (300)
- `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_TOPIC_RAW`, `KAFKA_TOPIC_PRED`
- `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
- `MODEL_PATH` (там где у нас сохранены все возможные стейты бустингов)

## dbt / ETL
- Конфиг: `dbt/dbt_project.yml`, `dbt/profiles.yml` (использует env Postgres).
- Модели: `dbt/models/ohlcv_features.sql` (окно/лаги/вола по 5m свечам), `prediction_summary.sql` (последние предсказания по тикерам).
- Источник: Postgres таблицы `ohlcv_raw`, `predictions` (пишет приложение).
- Планировщик: в compose сервис `dbt` крутит `dbt build` раз в 5 минут. Для другого интервала измените `sleep` в команде сервиса.

## Что улучшить дальше
- Добавить мониторинг (Prometheus/Grafana) с метриками Kafka lag, latency инференса, качество модели.
- Обновление моделей оффлайн: отдельный пайплайн обучения + версионирование артефактов (MLflow/DVC).
- Привязать alerting на деградацию качества/данных и SLA по задержке.
