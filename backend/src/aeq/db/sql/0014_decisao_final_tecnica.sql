-- AEQ Manager 2.0 — migração 0014: decisão final após avaliação técnica (pedido de 19/12/2026)
--
-- O critério do departamento devolve «requer avaliação técnica» quando não há grupo válido
-- (ex.: peer n < 10) e só o BIAS pode decidir. Esses resultados ficam pendentes. Esta tabela
-- regista a decisão FINAL do avaliador: aceitável, falha ou não avaliável, com justificação.
--
-- Regras:
-- * só de acrescento; uma correcção é uma nova linha, e vale a mais recente por decisão;
-- * fica presa à decisão automática (decision_id) que reviu. Se o resultado for reavaliado
--   (nova decisão), a revisão anterior deixa de se aplicar e tem de ser refeita;
-- * a decisão automática NÃO é alterada: a final é uma camada por cima, auditável.
SET search_path TO aeq;

CREATE TABLE technical_review (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    decision_id    bigint NOT NULL REFERENCES decision(id),
    final_outcome  text NOT NULL CHECK (final_outcome IN ('aceitavel', 'falha', 'nao_avaliavel')),
    justification  text NOT NULL CHECK (length(btrim(justification)) >= 10),
    reviewer       text NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE technical_review IS
    'Decisão final do avaliador sobre um resultado «requer avaliação técnica» (append-only)';
CREATE INDEX technical_review_decision ON technical_review (decision_id, id);
CREATE TRIGGER technical_review_immutable BEFORE UPDATE OR DELETE ON technical_review
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- Só se pode rever uma decisão «avaliacao_tecnica».
CREATE FUNCTION aeq.technical_review_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM aeq.decision d
                   WHERE d.id = NEW.decision_id AND d.outcome = 'avaliacao_tecnica') THEN
        RAISE EXCEPTION 'Só decisões «requer avaliação técnica» admitem decisão final'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER technical_review_only_pending BEFORE INSERT ON technical_review
    FOR EACH ROW EXECUTE FUNCTION aeq.technical_review_guard();

CREATE VIEW v_technical_review_current AS
SELECT DISTINCT ON (decision_id) *
FROM technical_review
ORDER BY decision_id, id DESC;
COMMENT ON VIEW v_technical_review_current IS 'Grão: decisão final vigente por decisão automática';
