-- AEQ Manager 2.0 — migração 0007: equipamentos do CORE e plano de acompanhamento
--
-- Pedido de 16/12/2026. Fonte: "Plano de Acompanhamento" de equipamentos (Excel do CORE,
-- livro PLANO_ACOMPANHAMENTO-EQUIP.), carregado pelo comando `equipamentos`, que mostra as
-- diferenças antes de aplicar (mesmo mecanismo do catálogo de análises).
--
-- A tabela `instrument` (0001, ainda vazia) passa a ser o registo de equipamentos: já é a
-- referida por result_key.instrument_id, que permite vários resultados por amostra (um por
-- equipamento). Nada se apaga: equipamento ausente da listagem fica inactivo.
--
-- Duas fontes (decisão de 16/12/2026):
--   * aplicação de gestão de equipamentos (CSV) — identidade (número + n.º de série), área,
--     fornecedor, modelo, linha, datas de início/fim de serviço, obsoleto;
--   * Plano de Acompanhamento (Excel) — LCIN, imobilizado, OBS e plano de manutenção/
--     calibração; cria só os equipamentos de apoio que não estão no CSV.
-- O Nr. LAB é uma POSIÇÃO e reutiliza-se quando um equipamento é substituído (ex.: CRL-302
-- e602 → e801 em 2024): a chave é (Nr. LAB, n.º de série normalizado). Pode haver
-- sobreposição de datas no mesmo número (validação/uso em paralelo — confirmado para o
-- CRL-302); um resultado de AEQ nesse intervalo é atribuído manualmente.
SET search_path TO aeq;

ALTER TABLE catalog_load DROP CONSTRAINT catalog_load_kind_check;
ALTER TABLE catalog_load ADD CONSTRAINT catalog_load_kind_check
    CHECK (kind IN ('core_analysis', 'equipment', 'equipment_registry'));

ALTER TABLE instrument
    ADD COLUMN designation   text,            -- "Designação" sem o código [LCIN-...]
    ADD COLUMN location_note text,            -- texto após "|" na designação (ex.: HEM)
    ADD COLUMN lcin_code     text,            -- instrução técnica do Laboratório Central [LCIN-...]
    ADD COLUMN brand         text,
    ADD COLUMN asset_number  text,            -- "Imobilizado"
    ADD COLUMN notes         text,            -- "OBS" (ex.: emprestado a outro departamento)
    ADD COLUMN serial_key    text,            -- n.º de série normalizado (chave)
    ADD COLUMN area          text,            -- "N Areas" (CSV)
    ADD COLUMN line_name     text,            -- "Modulo" (CSV): linha/sistema, ex.: Cobas 8000-3
    ADD COLUMN robotics      boolean,
    ADD COLUMN service_start date,
    ADD COLUMN service_end   date,
    ADD COLUMN obsolete      boolean NOT NULL DEFAULT false,
    ADD COLUMN source        text NOT NULL DEFAULT 'plano' CHECK (source IN ('csv', 'plano')),
    ADD COLUMN aeq_relevant  boolean NOT NULL DEFAULT false,
    ADD COLUMN created_at    timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN updated_at    timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN created_load_id integer REFERENCES catalog_load,
    ADD COLUMN updated_load_id integer REFERENCES catalog_load;
COMMENT ON COLUMN instrument.internal_number IS 'Nr. LAB normalizado (ex.: CRL-101); reutiliza-se';
ALTER TABLE instrument DROP CONSTRAINT instrument_internal_number_key;
ALTER TABLE instrument ADD CONSTRAINT instrument_identity
    UNIQUE NULLS NOT DISTINCT (internal_number, serial_key);
ALTER TABLE instrument ADD CONSTRAINT instrument_service_dates
    CHECK (service_end IS NULL OR service_start IS NULL OR service_end >= service_start);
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

-- Equipamento em serviço numa data (para atribuir resultados de AEQ). Pode devolver mais de
-- um por número durante uma sobreposição.
CREATE FUNCTION instruments_in_service(p_number text, p_on date)
RETURNS SETOF instrument LANGUAGE sql STABLE AS $$
    SELECT * FROM aeq.instrument
    WHERE internal_number = p_number AND active
      AND (service_start IS NULL OR service_start <= p_on)
      AND (service_end IS NULL OR service_end > p_on)
$$;
