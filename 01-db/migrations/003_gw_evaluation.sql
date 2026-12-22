-- ml.gw_evaluation: scores of the stored predictions of each finished gameweek, next to naive baselines.
-- Safe on a fresh database created from 03-ml/db/schema.py, which may already have the table.

create schema if not exists ml;

create table if not exists ml.gw_evaluation (
    season_id        smallint      not null,
    gameweek_id      smallint      not null,
    horizon          smallint      not null,
    name             varchar(50)   not null,   -- 'model' or a baseline name
    run_id           uuid,                     -- the model's run; null for baselines
    before_deadline  boolean,                  -- null for baselines
    n                integer,
    n_active         integer,
    spearman_active  numeric(8,4),
    spearman_all     numeric(8,4),
    top11            numeric(8,4),
    top20            numeric(8,4),
    mae              numeric(8,4),             -- null for baselines that are not on the points scale
    evaluated_at     timestamptz   default now(),
    primary key (season_id, gameweek_id, horizon, name)
);
