-- AEQ Manager 2.0 — migração 0006: catálogo de análises do CORE (LIS Edeia)
--
-- Pedido de 16/12/2026: tabela estrutural com as análises que o CORE faz (código Edeia,
-- sigla, nome), com data de criação/actualização e histórico. Fonte: listagem exportada do
-- Edeia (Excel), carregada pelo comando `catalogo-core`, que mostra as diferenças antes de
-- aplicar.
--
-- Regras:
--   * O código Edeia é TEXTO: a listagem tem códigos com sufixo (ex.: "128H", "141S").
--   * Nada se apaga: uma análise que deixa de vir na listagem fica inactiva (active=false).
--   * Cada carga fica registada (ficheiro, SHA-256, quem, quando, contagens) e cada
--     alteração de campo fica no histórico (append-only).
--   * A tabela `analyte` (código inteiro, usada pela avaliação) mantém-se; a ligação ao
--     catálogo faz-se por v_analyte_catalog. Unificar as duas é um passo posterior.
SET search_path TO aeq;

CREATE TABLE catalog_load (
    id          serial PRIMARY KEY,
    kind        text NOT NULL CHECK (kind IN ('core_analysis')),
    file_name   text NOT NULL,
    file_sha256 text NOT NULL CHECK (file_sha256 ~ '^[0-9a-f]{64}$'),
    loaded_by   text NOT NULL,
    loaded_at   timestamptz NOT NULL DEFAULT now(),
    n_rows      integer NOT NULL,
    n_new       integer NOT NULL,
    n_changed   integer NOT NULL,
    n_deactivated integer NOT NULL,
    n_reactivated integer NOT NULL,
    note        text
);
CREATE TRIGGER catalog_load_immutable BEFORE UPDATE OR DELETE ON catalog_load
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE TABLE core_analysis (
    edeia_code   text PRIMARY KEY CHECK (edeia_code ~ '^[0-9]+[A-Za-z/]?$'),
    sigla        text NOT NULL CHECK (btrim(sigla) <> ''),
    name         text NOT NULL CHECK (btrim(name) <> ''),
    description  text,
    sample_type  text,                 -- "Amostra" no Edeia (ex.: T.Soro-Gel)
    method       text,                 -- "Metodo" no Edeia
    work_groups  text[] NOT NULL DEFAULT '{}',  -- "Grupos de trabalho" (pista para equipamentos)
    edeia_modified_at timestamp,       -- "Ult. Modificação" no Edeia (hora local do LIS)
    active       boolean NOT NULL DEFAULT true,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    created_load_id integer NOT NULL REFERENCES catalog_load,
    updated_load_id integer NOT NULL REFERENCES catalog_load
);
CREATE INDEX core_analysis_sigla ON core_analysis (lower(sigla));
CREATE TRIGGER core_analysis_no_delete BEFORE DELETE ON core_analysis
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE TABLE core_analysis_history (
    id          bigserial PRIMARY KEY,
    edeia_code  text NOT NULL REFERENCES core_analysis,
    load_id     integer NOT NULL REFERENCES catalog_load,
    field       text NOT NULL,         -- nome da coluna, ou '*' para criação
    old_value   text,
    new_value   text,
    changed_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER core_analysis_history_immutable BEFORE UPDATE OR DELETE ON core_analysis_history
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- Analitos usados na avaliação × catálogo: um analito sem linha activa no catálogo
-- está fora do CORE (regra de 15/12) e deve ser revisto.
CREATE VIEW v_analyte_catalog AS
SELECT a.code AS analyte_code, a.name AS analyte_name,
       c.edeia_code, c.sigla, c.name AS catalog_name, c.active AS catalog_active
FROM analyte a
LEFT JOIN core_analysis c ON c.edeia_code = a.code::text;
