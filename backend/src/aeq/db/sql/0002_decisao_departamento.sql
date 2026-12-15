-- AEQ Manager 2.0 — migração 0002: decisão pelo critério do departamento
--
-- Cada decisão guarda TUDO o que a produziu: versão do resultado, versão (SHA-256) das tabelas
-- de critérios e de ETa, grupo de comparação escolhido e porquê, métricas usadas e a sua
-- origem (publicada pelo organizador ou calculada), regra e versão do motor.
-- Reavaliar com tabelas novas cria NOVAS decisões; as antigas deixam de ser vigentes mas
-- ficam (reprodutibilidade e auditoria). Valores de uma decisão nunca se alteram.
SET search_path TO aeq;

CREATE TABLE reference_table_version (
    id          serial PRIMARY KEY,
    kind        text NOT NULL CHECK (kind IN ('criterios', 'eta')),
    file_name   text NOT NULL,
    sha256      char(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    loaded_at   timestamptz NOT NULL DEFAULT now(),
    loaded_by   text NOT NULL,
    UNIQUE (kind, sha256)
);
CREATE TRIGGER reference_table_version_immutable BEFORE UPDATE OR DELETE ON reference_table_version
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE TABLE decision (
    id                   bigserial PRIMARY KEY,
    result_version_id    bigint NOT NULL REFERENCES result_version,
    criteria_table_id    integer NOT NULL REFERENCES reference_table_version,
    eta_table_id         integer NOT NULL REFERENCES reference_table_version,
    rule_text            text NOT NULL,             -- texto literal do critério de falha
    sdi_limit            numeric,
    eta_pct              numeric,                   -- NULL = sem ETa na tabela
    eta_source           text,
    eta_note             text,
    target_traceability  text NOT NULL CHECK (target_traceability IN ('VARSR', 'ANC/VANRSR')),
    comparison_group     text CHECK (comparison_group IN ('peer', 'todos')), -- NULL = nenhum válido
    comparison_reason    text NOT NULL,
    comparison_flags     jsonb NOT NULL DEFAULT '[]',
    group_n              integer,
    bias_pct             numeric,
    bias_origin          text CHECK (bias_origin IN ('publicado', 'calculado')),
    sdi                  numeric,
    sdi_origin           text CHECK (sdi_origin IN ('publicado', 'calculado')),
    outcome              text NOT NULL CHECK (outcome IN
        ('aceitavel', 'falha', 'pendente_eta', 'nao_avaliavel', 'avaliacao_tecnica')),
    justification        text NOT NULL,
    engine_version       text NOT NULL,
    is_current           boolean NOT NULL DEFAULT true,
    created_at           timestamptz NOT NULL DEFAULT now(),
    created_by           text NOT NULL,
    CHECK ((bias_pct IS NULL) = (bias_origin IS NULL)),
    CHECK ((sdi IS NULL) = (sdi_origin IS NULL))
);
-- Uma decisão vigente por versão de resultado (grão do reporting).
CREATE UNIQUE INDEX decision_one_current ON decision (result_version_id) WHERE is_current;

CREATE FUNCTION aeq.decision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Decisões não podem ser apagadas' USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF (to_jsonb(NEW) - 'is_current') IS DISTINCT FROM (to_jsonb(OLD) - 'is_current')
       OR (OLD.is_current = false AND NEW.is_current = true) THEN
        RAISE EXCEPTION 'Só é permitido retirar a vigência de uma decisão (reavaliar = nova decisão)'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER decision_guard BEFORE UPDATE OR DELETE ON decision
    FOR EACH ROW EXECUTE FUNCTION aeq.decision_guard();

CREATE VIEW v_decision_current AS
SELECT r.*, d.id AS decision_id, d.outcome, d.justification, d.comparison_group AS decision_group,
       d.comparison_reason, d.comparison_flags, d.group_n, d.bias_pct, d.bias_origin, d.sdi,
       d.sdi_origin, d.eta_pct, d.eta_source, d.sdi_limit, d.criteria_table_id, d.eta_table_id,
       d.created_at AS decided_at
FROM v_result_current r
JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current;
COMMENT ON VIEW v_decision_current IS 'Grão: 1 linha por result_key (versão e decisão vigentes).';
