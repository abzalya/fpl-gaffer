-- fixture_horizon: the upcoming-fixture columns for gameweek + horizon.
-- fixture_alias is a join to the features model's `upcoming` CTE.
-- Version: V2.0.0
{% macro fixture_horizon(horizon, fixture_alias) %}
    coalesce({{ fixture_alias }}.fixture_count, 0) as fixture_count_h{{ horizon }},
    {{ fixture_alias }}.difficulty                 as fixture_difficulty_h{{ horizon }},
    {{ fixture_alias }}.is_home                    as fixture_is_home_h{{ horizon }},
    {{ fixture_alias }}.opponent_team_id           as opponent_team_id_h{{ horizon }},
    {{ fixture_alias }}.opponent_strength          as opponent_strength_h{{ horizon }}
{%- endmacro %}
