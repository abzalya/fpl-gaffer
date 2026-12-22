-- ml.model_artefacts: the gate's decision on each judged model, and at most one production model per horizon.
-- Safe to run twice. On a fresh database the table does not exist yet and 03-ml/db/schema.py
-- creates it with the column and the index.

do $$
begin
    if to_regclass('ml.model_artefacts') is not null then
        alter table ml.model_artefacts add column if not exists gate jsonb;

        create unique index if not exists uq_model_artefacts_production_horizon
            on ml.model_artefacts (horizon)
            where is_production;
    end if;
end
$$;
