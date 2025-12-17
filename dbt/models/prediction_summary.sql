with latest as (
    select
        symbol,
        ts,
        pred_class,
        proba_down,
        proba_side,
        proba_up,
        row_number() over (partition by symbol order by ts desc) as rn
    from {{ source('public', 'predictions') }}
)
select
    symbol,
    ts as last_ts,
    pred_class as last_pred_class,
    proba_down,
    proba_side,
    proba_up
from latest
where rn = 1
order by symbol;
