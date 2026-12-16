-- AEQ Manager 2.0 — migração 0011: analitos inscritos por programa (código Edeia)
--
-- Pedido de 16/12/2026: relação programa × código Edeia exportada da aplicação anterior do
-- laboratório (analitos_programa.csv). Carregada pelo comando `analitos-programa` (simula;
-- --aplicar grava).
--
-- Correcção ao modelo de 0010, imposta pelos dados reais: o código interno do laboratório NÃO
-- é único por programa — na ECAT um código agrupa vários programas do organizador (E38 =
-- 202, 402, 406, 407, 408, 411, 412, 417; E65 = 207, 210, 415). Passa a ser um código de
-- agrupamento do laboratório: pode repetir-se DENTRO do mesmo organizador, nunca entre
-- organizadores (gatilho).
SET search_path TO aeq;

ALTER TABLE catalog_load DROP CONSTRAINT catalog_load_kind_check;
ALTER TABLE catalog_load ADD CONSTRAINT catalog_load_kind_check
    CHECK (kind IN ('core_analysis', 'equipment', 'equipment_registry', 'eqa_catalog',
                    'eqa_analytes'));

DROP INDEX scheme_internal_code;
ALTER TABLE scheme DROP CONSTRAINT scheme_provider_id_code_key;
CREATE INDEX scheme_internal_code ON scheme (upper(code)) WHERE code IS NOT NULL;
COMMENT ON COLUMN scheme.code IS
    'Código interno do laboratório (L2, N3, E38...); pode agrupar vários programas do mesmo '
    'organizador; NULL = a fornecer';

CREATE FUNCTION aeq.scheme_code_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.code IS NOT NULL AND EXISTS (
        SELECT 1 FROM aeq.scheme s
        WHERE upper(s.code) = upper(NEW.code) AND s.provider_id <> NEW.provider_id
          AND s.id <> NEW.id) THEN
        RAISE EXCEPTION 'Código interno % já usado por outro organizador', NEW.code
            USING ERRCODE = 'unique_violation', CONSTRAINT = 'scheme_code_other_provider';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER scheme_code_guard BEFORE INSERT OR UPDATE OF code, provider_id ON scheme
    FOR EACH ROW EXECUTE FUNCTION aeq.scheme_code_guard();

-- Analitos inscritos em cada programa (código Edeia em TEXTO, como core_analysis). Não há FK
-- para core_analysis: a relação traz códigos de componentes de perfis (ex.: 101537) que não
-- constam da listagem de análises activas; a pertença ao CORE vê-se por junção.
CREATE TABLE scheme_analyte (
    id          serial PRIMARY KEY,
    scheme_id   integer NOT NULL REFERENCES scheme,
    edeia_code  text NOT NULL CHECK (edeia_code ~ '^[0-9]+[A-Za-z/]?$'),
    parameter   text NOT NULL CHECK (btrim(parameter) <> ''),  -- nome na fonte
    area        text,
    active      boolean NOT NULL DEFAULT true,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    created_load_id integer REFERENCES catalog_load,
    updated_load_id integer REFERENCES catalog_load,
    UNIQUE (scheme_id, edeia_code)
);
CREATE INDEX scheme_analyte_edeia ON scheme_analyte (edeia_code);
CREATE TRIGGER scheme_analyte_no_delete BEFORE DELETE ON scheme_analyte
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();
