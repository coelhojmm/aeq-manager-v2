-- AEQ Manager 2.0 — migração 0015: características das amostras AEQ (pedido de 20/12/2026)
--
-- José Coelho (20/12/2026): «as características das amostras são um aspeto importante e devem
-- ser extraídas». O relatório mensal de 2023 mostrava-as por resultado (ex.: «single donor serum
-- from a patient with active thyroiditis…», UK NEQAS).
--
-- Facto verificado a 20/12/2026: os relatórios individuais LabScala da Labquality (L2, L15, L13,
-- L77) NÃO trazem a descrição da amostra; ela vem noutros documentos do organizador (relatório
-- final global / instruções). Por isso a descrição é registada por (programa, ronda, amostra),
-- com a ORIGEM declarada: manual, carga CSV ou extraída de um documento (quando houver extractor).
--
-- Regras: só de acrescento; uma correcção é uma nova linha e vale a mais recente.
SET search_path TO aeq;

CREATE TABLE sample_info (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scheme_id    integer NOT NULL REFERENCES scheme(id),
    round_label  text NOT NULL CHECK (length(btrim(round_label)) > 0),
    sample_label text NOT NULL CHECK (length(btrim(sample_label)) > 0),
    description  text NOT NULL CHECK (length(btrim(description)) >= 3),
    source       text NOT NULL CHECK (source IN ('manual', 'csv', 'extraida')),
    source_ref   text,          -- ficheiro CSV ou documento de origem (nome/SHA-256)
    author       text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE sample_info IS
    'Características (descrição do material) de cada amostra AEQ por programa e ronda (append-only)';
CREATE INDEX sample_info_key ON sample_info (scheme_id, round_label, sample_label, id);
CREATE TRIGGER sample_info_immutable BEFORE UPDATE OR DELETE ON sample_info
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE VIEW v_sample_info_current AS
SELECT DISTINCT ON (scheme_id, round_label, sample_label) *
FROM sample_info
ORDER BY scheme_id, round_label, sample_label, id DESC;
COMMENT ON VIEW v_sample_info_current IS
    'Grão: descrição vigente por (programa, ronda, amostra)';
