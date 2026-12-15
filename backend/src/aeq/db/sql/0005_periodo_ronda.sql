-- AEQ Manager 2.0 — migração 0005: período (mês) de cada ronda para o relatório mensal
--
-- Decisão de 15/12/2026: cada ronda conta no MÊS DE RECEÇÃO do relatório de avaliação.
-- * 'rececao': escrito na 1.ª importação da ronda (data de receção indicada, ou a data da
--   importação por omissão);
-- * 'manual': correcção posterior, com nota obrigatória;
-- * 'organizador': mês da ronda impresso no relatório — só informativo / último recurso.
-- Nada se apaga. Prioridade: última manual > receção > organizador.
SET search_path TO aeq;

CREATE TABLE round_period (
    id          serial PRIMARY KEY,
    scheme_id   integer NOT NULL REFERENCES scheme,
    round_label text NOT NULL,
    period      date NOT NULL CHECK (extract(day FROM period) = 1),
    source      text NOT NULL CHECK (source IN ('organizador', 'rececao', 'manual')),
    note        text,
    set_by      text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CHECK (source <> 'manual' OR length(trim(coalesce(note, ''))) >= 5)
);
CREATE TRIGGER round_period_immutable BEFORE UPDATE OR DELETE ON round_period
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE VIEW v_round_period_current AS
SELECT DISTINCT ON (scheme_id, round_label) scheme_id, round_label, period, source, note, set_by,
       created_at
FROM round_period
ORDER BY scheme_id, round_label,
         CASE source WHEN 'manual' THEN 0 WHEN 'rececao' THEN 1 ELSE 2 END, id DESC;
COMMENT ON VIEW v_round_period_current IS 'Grão: 1 linha por (programa, ronda).';
