-- rolling_avg: per match over the last N rows. A double gameweek counts as two matches.
{% macro rolling_avg(column, partition_by, order_by, window_size) %}
    sum({{ column }}) over (
        partition by {{ partition_by }}
        order by {{ order_by }}
        rows between {{ window_size - 1 }} preceding and current row)::numeric
    / nullif(sum(fixture_count) over (
        partition by {{ partition_by }}
        order by {{ order_by }}
        rows between {{ window_size - 1 }} preceding and current row), 0)
{%- endmacro %}
