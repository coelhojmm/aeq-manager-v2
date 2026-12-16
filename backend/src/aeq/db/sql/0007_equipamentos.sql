-- AEQ Manager 2.0 — migração 0007: equipamentos do CORE e plano de acompanhamento
--
-- Pedido de 16/12/2026. Fonte: "Plano de Acompanhamento" de equipamentos (Excel do CORE,
-- livro PLANO_ACOMPANHAMENTO-EQUIP.), carregado pelo comando `equipamentos`, que mostra as
-- diferenças antes de aplicar (mesmo mecanismo do catálogo de análises).
--
-- A tabela `instrument` (0001, ainda vazia) passa a ser o registo de equipamentos: já é a
-- referida por result_key.instrument_id, que permite vários resultados por amostra (um por
-- equipamento). Nada se apaga: equipamento ausente da listagem fica inactivo.
SET search_path TO aeq;

ALTER TABLE catalog_load DROP CONSTRAINT catalog_load_kind_check;
ALTER TABLE catalog_load ADD CONSTRAINT catalog_load_kind_check
    CHECK (kind IN ('core_analysis', 'equipment'));

ALTER TABLE instrument
    ADD COLUMN designation   text,            -- "Designação" sem o código [LCIN-...]
    ADD COLUMN location_note text,            -- texto após "|" na designação (ex.: HEM)
    ADD COLUMN lcin_code     text,            -- instrução técnica do Laboratório Central [LCIN-...]
    ADD COLUMN brand         text,
    ADD COLUMN asset_number  text,            -- "Imobilizado"
    ADD COLUMN notes         text,            -- "OBS" (ex.: emprestado a outro departamento)
    ADD COLUMN aeq_relevant  boolean NOT NULL DEFAULT false,
    ADD COLUMN created_at    timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN updated_at    timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN created_load_id integer REFERENCES catalog_load,
    ADD COLUMN updated_load_id integer REFERENCES catalog_load;
COMMENT ON COLUMN instrument.internal_number IS 'Nr. LAB normalizado (ex.: CRL-101)';
CREATE TRIGGER instrument_no_delete BEFORE DELETE ON instrument
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE TABLE instrument_history (
    id          bigserial PRIMARY KEY,
    instrument_id integer NOT NULL REFERENCES instrument,
    load_id     integer NOT NULL REFERENCES catalog_load,
    field       text NOT NULL,          -- coluna alterada, '*' = criação, 'plano' = plano
    old_value   text,
    new_value   text,
    changed_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER instrument_history_immutable BEFORE UPDATE OR DELETE ON instrument_history
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- Plano de acompanhamento (manutenção e calibração/verificação). Cada carga que altera o
-- plano de um equipamento grava o plano completo desse equipamento; vale o da carga mais
-- recente (v_instrument_plan_current). Linhas imutáveis.
CREATE TABLE instrument_plan (
    id            bigserial PRIMARY KEY,
    instrument_id integer NOT NULL REFERENCES instrument,
    load_id       integer NOT NULL REFERENCES catalog_load,
    activity      text NOT NULL CHECK (activity IN ('manutencao', 'calibracao')),
    -- D/S/M/A = diária/semanal/mensal/anual; as restantes vêm da coluna "Outros"
    frequency     text NOT NULL CHECK (frequency IN
        ('D', 'S', 'M', 'A', 'quando_necessario', 'contrato_externo')),
    times         smallint NOT NULL DEFAULT 1 CHECK (times BETWEEN 1 AND 52),
    -- legenda: L = laboratório com registo no equipamento; Lsr = laboratório sem registo;
    -- Lr = laboratório com registo em modelo próprio; E = entidade externa
    executor      text NOT NULL CHECK (executor IN ('L', 'Lsr', 'Lr', 'E')),
    source_text   text NOT NULL         -- texto original da célula
);
CREATE TRIGGER instrument_plan_immutable BEFORE UPDATE OR DELETE ON instrument_plan
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE VIEW v_instrument_plan_current AS
SELECT p.* FROM instrument_plan p
JOIN (SELECT instrument_id, max(load_id) AS load_id FROM instrument_plan GROUP BY 1) m
  USING (instrument_id, load_id);
