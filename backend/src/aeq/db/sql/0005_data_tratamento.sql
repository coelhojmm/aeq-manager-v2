-- AEQ Manager 2.0 — migração 0005: "Data tratamento" de cada ensaio (ronda)
--
-- Decisão de 16/12/2026: cada ensaio (programa + ronda) tem UMA data de tratamento, comum a
-- todos os analitos. É essa data que conta para o estudo de desempenho e para a inclusão no
-- relatório mensal. Ensaio sem data = "por tratar" (fora dos meses).
-- Nada se apaga: uma alteração é um novo registo (com nota obrigatória, verificada no
-- serviço); vale o mais recente.
SET search_path TO aeq;

CREATE TABLE round_treatment (
    id          serial PRIMARY KEY,
    scheme_id   integer NOT NULL REFERENCES scheme,
    round_label text NOT NULL,
    treated_on  date NOT NULL,
    note        text,
    set_by      text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER round_treatment_immutable BEFORE UPDATE OR DELETE ON round_treatment
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE VIEW v_round_treatment_current AS
SELECT DISTINCT ON (scheme_id, round_label) scheme_id, round_label, treated_on, note, set_by,
       created_at
FROM round_treatment
ORDER BY scheme_id, round_label, id DESC;
COMMENT ON VIEW v_round_treatment_current IS 'Grão: 1 linha por (programa, ronda) com data.';
