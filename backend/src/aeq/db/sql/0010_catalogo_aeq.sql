-- AEQ Manager 2.0 — migração 0010: catálogo AEQ (organizadores, centros, programas, inscrições)
--
-- Pedido de 16/12/2026: página «Programas AEQ», análoga à de Equipamentos. Hierarquia
-- confirmada por J. Coelho: organizador > [centro gestor, opcional] > programa (= "ensaio")
-- > ronda > amostra > analito > equipamento (módulo). O INSA é DISTRIBUIDOR (e também
-- organizador dos programas PNAEQ).
--
-- Fonte inicial: tabela consolidada ensaios_INSA_2027.xlsx (folha "Ensaios"), carregada pelo
-- comando `catalogo-aeq`, que simula e só grava com --aplicar. Depois da carga inicial a
-- página é a fonte de verdade; recargas mostram as diferenças.
--
-- Regras:
--   * As tabelas `provider` e `scheme` (0001) passam a ser o catálogo; `scheme.code` é o
--     CÓDIGO INTERNO do laboratório (L2, N3, R1, ...) — pode faltar (a fornecer) e, quando
--     existe, é único em todo o catálogo. A chave do organizador é (provider, org_code).
--   * Nada se apaga: programa que deixa de ser usado fica inactivo.
--   * Cada alteração (carga ou edição na página) fica no histórico imutável, com motivo
--     quando é manual.
SET search_path TO aeq;

ALTER TABLE catalog_load DROP CONSTRAINT catalog_load_kind_check;
ALTER TABLE catalog_load ADD CONSTRAINT catalog_load_kind_check
    CHECK (kind IN ('core_analysis', 'equipment', 'equipment_registry', 'eqa_catalog'));

-- Organizadores ----------------------------------------------------------------------------
ALTER TABLE provider
    ADD COLUMN country    text,
    ADD COLUMN website    text,
    ADD COLUMN notes      text,
    ADD COLUMN active     boolean NOT NULL DEFAULT true,
    ADD COLUMN created_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();
CREATE TRIGGER provider_no_delete BEFORE DELETE ON provider
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- Centros: centro gestor (o organizador delega a gestão de vários programas, ex.: centros da
-- UK NEQAS) ou entidade colaboradora (ex.: DEKS avalia os resultados de ECAT-1001).
CREATE TABLE eqa_centre (
    id          serial PRIMARY KEY,
    provider_id smallint REFERENCES provider,       -- NULL = entidade externa ao organizador
    name        text NOT NULL UNIQUE CHECK (btrim(name) <> ''),
    role        text NOT NULL CHECK (role IN ('gestor', 'colaborador')),
    notes       text,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER eqa_centre_no_delete BEFORE DELETE ON eqa_centre
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- Programas --------------------------------------------------------------------------------
ALTER TABLE scheme ALTER COLUMN code DROP NOT NULL;
COMMENT ON COLUMN scheme.code IS 'Código interno do laboratório (L2, N3, R1...); NULL = a fornecer';
CREATE UNIQUE INDEX scheme_internal_code ON scheme (upper(code)) WHERE code IS NOT NULL;
ALTER TABLE scheme
    ADD COLUMN org_code         text,      -- código do organizador (2200, 404, RQ9175, 3N...)
    ADD COLUMN org_code_by_lab  boolean NOT NULL DEFAULT false, -- atribuído pelo laboratório
    ADD COLUMN distributor_id   smallint REFERENCES provider,  -- ex.: INSA
    ADD COLUMN distributor_code text,      -- código no distribuidor (LQ-2200, ECAT-404)
    ADD COLUMN centre_id        integer REFERENCES eqa_centre,
    ADD COLUMN centre_inferred  boolean NOT NULL DEFAULT false, -- centro deduzido, a confirmar
    ADD COLUMN centre_note      text,
    ADD COLUMN group_name       text,      -- agrupamento do organizador (ECAT "Programme")
    ADD COLUMN name_pt          text,      -- nome PT (livro PNAEQ / INSA)
    ADD COLUMN name_short       text,      -- nome curto usado no laboratório
    ADD COLUMN language         text CHECK (language IS NULL OR language ~ '^[a-z]{2}$'),
    ADD COLUMN area             text,
    ADD COLUMN rounds_per_year  smallint CHECK (rounds_per_year IS NULL
                                                OR rounds_per_year BETWEEN 1 AND 52),
    ADD COLUMN rounds_text      text,
    ADD COLUMN samples_text     text,
    ADD COLUMN parameters_text  text,      -- parâmetros (PT)
    ADD COLUMN examinations_en  text,      -- parâmetros no catálogo do organizador
    -- acreditação ISO/IEC 17043 do programa: sim / parcial (com excepções) / nao; NULL = ?
    ADD COLUMN accreditation    text CHECK (accreditation IN ('sim', 'parcial', 'nao')),
    ADD COLUMN accreditation_text text,
    ADD COLUMN results_per_set  smallint CHECK (results_per_set IS NULL OR results_per_set > 0),
    ADD COLUMN eqa3             boolean,
    ADD COLUMN poct             boolean,
    ADD COLUMN notes            text,
    ADD COLUMN responsible      text,      -- responsável no departamento
    ADD COLUMN website          text,
    ADD COLUMN legend_mark      text,      -- marca da lista do laboratório (significado a confirmar)
    ADD COLUMN source_text      text,      -- fontes da informação
    ADD COLUMN source           text NOT NULL DEFAULT 'importacao'
                                CHECK (source IN ('importacao', 'carga', 'manual')),
    ADD COLUMN active           boolean NOT NULL DEFAULT true,
    ADD COLUMN created_at       timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN updated_at       timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN created_load_id  integer REFERENCES catalog_load,
    ADD COLUMN updated_load_id  integer REFERENCES catalog_load;
CREATE UNIQUE INDEX scheme_org_code ON scheme (provider_id, upper(org_code))
    WHERE org_code IS NOT NULL;
CREATE TRIGGER scheme_no_delete BEFORE DELETE ON scheme
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- Inscrição anual (uma linha por programa e ano) --------------------------------------------
CREATE TABLE scheme_enrolment (
    id             serial PRIMARY KEY,
    scheme_id      integer NOT NULL REFERENCES scheme,
    year           smallint NOT NULL CHECK (year BETWEEN 2000 AND 2100),
    status         text NOT NULL CHECK (status IN ('inscrito', 'a_confirmar', 'nao_inscrito')),
    rounds_planned smallint CHECK (rounds_planned IS NULL OR rounds_planned BETWEEN 1 AND 52),
    notes          text,
    updated_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (scheme_id, year)
);
CREATE TRIGGER scheme_enrolment_no_delete BEFORE DELETE ON scheme_enrolment
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- Histórico (imutável) ---------------------------------------------------------------------
CREATE TABLE scheme_history (
    id          bigserial PRIMARY KEY,
    scheme_id   integer NOT NULL REFERENCES scheme,
    load_id     integer REFERENCES catalog_load,
    changed_by  text,
    reason      text,
    field       text NOT NULL,   -- coluna, '*' = criação, 'inscricao:AAAA' = inscrição
    old_value   text,
    new_value   text,
    changed_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT scheme_history_origin CHECK (
        load_id IS NOT NULL
        OR (changed_by IS NOT NULL AND reason IS NOT NULL AND length(btrim(reason)) >= 5))
);
CREATE TRIGGER scheme_history_immutable BEFORE UPDATE OR DELETE ON scheme_history
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();
