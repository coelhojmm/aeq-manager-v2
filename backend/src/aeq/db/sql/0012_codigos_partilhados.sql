-- AEQ Manager 2.0 — migração 0012: códigos internos partilhados entre organizadores (excepção)
--
-- A migração 0011 impede que o mesmo código interno seja usado por programas de organizadores
-- diferentes (protege contra erros de digitação). Decisão do laboratório (17/12/2026): o PNAEQ
-- 1B (INSA, «Screen 1») e o ECAT 502 («Screen 2») formam o mesmo grupo interno E36 — a tabela
-- de critérios do departamento já os agrupa assim. Solução mínima: a regra mantém-se, mas um
-- código pode ser declarado PARTILHADO, com motivo, nesta tabela (só inserções; imutável).
SET search_path TO aeq;

CREATE TABLE scheme_code_shared (
    code        text PRIMARY KEY CHECK (code = upper(code) AND length(code) BETWEEN 1 AND 20),
    reason      text NOT NULL CHECK (length(btrim(reason)) >= 5),
    created_by  text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE scheme_code_shared IS
    'Códigos internos que podem ser partilhados por programas de organizadores diferentes';
CREATE TRIGGER scheme_code_shared_immutable BEFORE UPDATE OR DELETE ON scheme_code_shared
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

INSERT INTO scheme_code_shared (code, reason, created_by) VALUES
    ('E36', 'Decisão do laboratório 17/12/2026: PNAEQ 1B (Screen 1) e ECAT 502 (Screen 2) '
            'formam o grupo interno E36, como na tabela de critérios do departamento.',
     'migracao-0012');

CREATE OR REPLACE FUNCTION aeq.scheme_code_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.code IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM aeq.scheme_code_shared c WHERE c.code = upper(NEW.code))
       AND EXISTS (
        SELECT 1 FROM aeq.scheme s
        WHERE upper(s.code) = upper(NEW.code) AND s.provider_id <> NEW.provider_id
          AND s.id <> NEW.id) THEN
        RAISE EXCEPTION 'Código interno % já usado por outro organizador', NEW.code
            USING ERRCODE = 'unique_violation', CONSTRAINT = 'scheme_code_other_provider';
    END IF;
    RETURN NEW;
END $$;
