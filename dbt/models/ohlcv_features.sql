with base as (
    select
        symbol,
        ts,
        open::double precision as open,
        high::double precision as high,
        low::double precision as low,
        close::double precision as close,
        volume::double precision as volume
    from {{ source('public', 'ohlcv_raw') }}
),
with_log as (
    select
        *,
        ln(close) as log_close
    from base
),
lags as (
    select
        *,
        lag(log_close, 1) over (partition by symbol order by ts) as log_close_lag,
        lag(log_close, 2) over (partition by symbol order by ts) as log_close_lag2
    from with_log
),
returns as (
    select
        *,
        (log_close - log_close_lag) as logret_1m
    from lags
),
lagged as (
    select
        *,
        lag(logret_1m, 1) over (partition by symbol order by ts) as logret_lag_1,
        lag(logret_1m, 2) over (partition by symbol order by ts) as logret_lag_2,
        lag(logret_1m, 3) over (partition by symbol order by ts) as logret_lag_3,
        lag(logret_1m, 5) over (partition by symbol order by ts) as logret_lag_5,
        lag(logret_1m, 10) over (partition by symbol order by ts) as logret_lag_10,
        lag(logret_1m, 15) over (partition by symbol order by ts) as logret_lag_15
    from returns
),
rolling as (
    select
        *,
        avg(logret_1m) over (partition by symbol order by ts rows between 4 preceding and current row) as roll_mean_ret_5,
        stddev_pop(logret_1m) over (partition by symbol order by ts rows between 4 preceding and current row) as roll_std_ret_5,
        avg(logret_1m) over (partition by symbol order by ts rows between 14 preceding and current row) as roll_mean_ret_15,
        stddev_pop(logret_1m) over (partition by symbol order by ts rows between 14 preceding and current row) as roll_std_ret_15,
        avg(logret_1m) over (partition by symbol order by ts rows between 59 preceding and current row) as roll_mean_ret_60,
        stddev_pop(logret_1m) over (partition by symbol order by ts rows between 59 preceding and current row) as roll_std_ret_60,
        avg(volume) over (partition by symbol order by ts rows between 4 preceding and current row) as roll_mean_vol_5,
        stddev_pop(volume) over (partition by symbol order by ts rows between 4 preceding and current row) as roll_std_vol_5,
        avg(volume) over (partition by symbol order by ts rows between 14 preceding and current row) as roll_mean_vol_15,
        stddev_pop(volume) over (partition by symbol order by ts rows between 14 preceding and current row) as roll_std_vol_15,
        avg(volume) over (partition by symbol order by ts rows between 59 preceding and current row) as roll_mean_vol_60,
        stddev_pop(volume) over (partition by symbol order by ts rows between 59 preceding and current row) as roll_std_vol_60
    from lagged
),
candles as (
    select
        *,
        (high - low) as hl_range,
        (close - open) as body,
        (greatest(high, close) - least(open, close)) as upper_wick,
        (least(open, close) - low) as lower_wick,
        case when open <> 0 then (close - open) / open else null end as body_pct
    from rolling
),
boll as (
    select
        *,
        avg(close) over (partition by symbol order by ts rows between 19 preceding and current row) as bb_ma20,
        stddev_pop(close) over (partition by symbol order by ts rows between 19 preceding and current row) as bb_sd20
    from candles
),
final as (
    select
        *,
        (bb_ma20 + 2 * bb_sd20) as bb_up,
        (bb_ma20 - 2 * bb_sd20) as bb_dn,
        case when (bb_up - bb_dn) <> 0 then (close - bb_dn) / (bb_up - bb_dn) else null end as bb_pos,
        extract(isodow from ts)::int - 1 as day_of_week,
        extract(epoch from ts)::bigint as ts_epoch
    from boll
)

select * from final;
