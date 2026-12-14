-- AEQ Manager 2.0 — esquema base (migração 0001)
--
-- Princípios:
--   * uma única via de escrita (serviços da aplicação); a base defende os invariantes por si,
--     mesmo contra SQL manual: RAW imutável, auditoria append-only, valores de versões imutáveis;
--   * correcções criam uma NOVA versão do resultado e um evento de correcção — nada é apagado;
--   * no máximo uma versão vigente por resultado e uma avaliação vigente por (versão, critério,
--     métrica) — índices únicos parciais, o que impede a multiplicação de linhas no reporting;
--   * cada vista de reporting declara o seu grão (comentário) e é testada: linhas = chaves.

CREATE SCHEMA IF NOT EXISTS aeq;
SET search_path TO aeq;

-- Função genérica: bloqueia UPDATE/DELETE em tabelas imutáveis -----------------------------
CREATE FUNCTION aeq.forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Tabela % é imutável (% recusado)', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'insufficient_privilege';
END $$;

-- ===========================================================================================
-- Catálogos
-- ===========================================================================================
CREATE TABLE provider (
    id          smallserial PRIMARY KEY,
    code        text NOT NULL UNIQUE,              -- ex.: LABQUALITY, UKNEQAS, RIQAS
    name        text NOT NULL
);

CREATE TABLE scheme (
    id          serial PRIMARY KEY,
    provider_id smallint NOT NULL REFERENCES provider,
    code        text NOT NULL,                     -- ex.: L2, L15
    name        text NOT NULL,
    UNIQUE (provider_id, code)
);

CREATE TABLE lab_area (
    id          smallserial PRIMARY KEY,
    name        text NOT NULL UNIQUE               -- Química, Hemostase, ...
);

-- Analito = código interno do laboratório (Edeia). 185 e 3784 coexistem e nunca se fundem.
CREATE TABLE analyte (
    code        integer PRIMARY KEY CHECK (code > 0),
    name        text NOT NULL,
    lab_area_id smallint REFERENCES lab_area
);

-- Mapeamento do nome do analito no organizador para o código interno.
CREATE TABLE analyte_mapping (
    id            serial PRIMARY KEY,
    scheme_id     integer NOT NULL REFERENCES scheme,
    provider_name text NOT NULL,                   -- texto literal do relatório
    analyte_code  integer NOT NULL REFERENCES analyte,
    approved_by   text,
    approved_at   timestamptz,
    UNIQUE (scheme_id, provider_name)
);

-- Pares de analitos que não podem partilhar um mapeamento nem ser fundidos (invariante I4).
CREATE TABLE protected_analyte_pair (
    code_a integer NOT NULL REFERENCES analyte,
    code_b integer NOT NULL REFERENCES analyte,
    reason text NOT NULL,
    PRIMARY KEY (code_a, code_b),
    CHECK (code_a < code_b)
);

CREATE TABLE unit (
    code        text PRIMARY KEY                   -- ex.: mmol/L, mg/dL, %
);

CREATE TABLE instrument (
    id              serial PRIMARY KEY,
    internal_number text NOT NULL UNIQUE,          -- número interno do laboratório
    serial_number   text,                          -- número de série do fabricante (distinto)
    model           text NOT NULL,
    lab_area_id     smallint REFERENCES lab_area,
    active          boolean NOT NULL DEFAULT true
);

-- ===========================================================================================
-- Documentos e extracção
-- ===========================================================================================
CREATE TABLE document (
    id             bigserial PRIMARY KEY,
    sha256         char(64) NOT NULL UNIQUE CHECK (sha256 ~ '^[0-9a-f]{64}$'), -- duplicado binário
    original_name  text NOT NULL,
    storage_uri    text NOT NULL,                  -- onde está o PDF original (inalterado)
    source         text NOT NULL CHECK (source IN ('upload','pasta','email','exportacao')),
    received_at    timestamptz NOT NULL DEFAULT now(),
    provider_id    smallint REFERENCES provider,
    scheme_id      integer REFERENCES scheme,
    round_label    text,
    report_kind    text,                           -- ronda, correcção oficial, fim de ciclo...
    supersedes_id  bigint REFERENCES document,     -- correcção oficial substitui (não apaga)
    triage_status  text NOT NULL DEFAULT 'por_triar'
        CHECK (triage_status IN ('por_triar','triado','quarentena','rejeitado'))
);

CREATE TABLE extraction_run (
    id              bigserial PRIMARY KEY,
    document_id     bigint NOT NULL REFERENCES document,
    parser_id       text NOT NULL,                 -- ex.: labquality.l2
    parser_version  text NOT NULL,
    contract_version text NOT NULL,
    method          text NOT NULL CHECK (method IN ('deterministico','ocr','ia_proposta','manual')),
    started_at      timestamptz NOT NULL DEFAULT now(),
    status          text NOT NULL CHECK (status IN ('ok','avisos','erro','quarentena')),
    messages        jsonb NOT NULL DEFAULT '[]'
);

-- RAW: o que foi lido do documento, literalmente. IMUTÁVEL (invariante I6).
CREATE TABLE raw_result (
    id                 bigserial PRIMARY KEY,
    extraction_run_id  bigint NOT NULL REFERENCES extraction_run,
    page               integer CHECK (page > 0),
    bbox               numeric[] CHECK (bbox IS NULL OR array_length(bbox, 1) = 4),
    sample_label       text NOT NULL,
    provider_analyte   text NOT NULL,
    comparison_group   text,                       -- grupo de comparação, literal
    result_literal     text,                       -- NULL = ausente no relatório (≠ zero)
    unit_literal       text,
    target_literal     text,
    sd_literal         text,
    n_participants_literal text,
    metrics_literal    jsonb NOT NULL DEFAULT '{}', -- ex.: {"D%": "-5,3", "z": "-1,2"}
    provider_grade_literal text,                    -- classificação do organizador, literal
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER raw_result_immutable BEFORE UPDATE OR DELETE ON raw_result
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- ===========================================================================================
-- Resultados (projecção tipada, versionada)
-- ===========================================================================================

-- Chave de negócio estável de um resultado: o que identifica "a mesma resposta".
CREATE TABLE result_key (
    id            bigserial PRIMARY KEY,
    scheme_id     integer NOT NULL REFERENCES scheme,
    round_label   text NOT NULL,
    sample_label  text NOT NULL,
    analyte_code  integer NOT NULL REFERENCES analyte,
    instrument_id integer REFERENCES instrument,   -- NULL = não aplicável ou por atribuir
    applicability text NOT NULL DEFAULT 'pending_review' CHECK (applicability IN
        ('equipment_required','not_applicable','mapping_required','pending_review')),
    UNIQUE NULLS NOT DISTINCT (scheme_id, round_label, sample_label, analyte_code, instrument_id)
);

CREATE TABLE result_version (
    id              bigserial PRIMARY KEY,
    result_key_id   bigint NOT NULL REFERENCES result_key,
    version_no      integer NOT NULL CHECK (version_no > 0),
    raw_result_id   bigint NOT NULL REFERENCES raw_result,   -- proveniência obrigatória
    status          text NOT NULL CHECK (status IN
        ('submetida','nao_submetida','nao_avaliada','educativa')),
    value_kind      text NOT NULL CHECK (value_kind IN ('quantitativo','qualitativo','ausente')),
    operator        text CHECK (operator IN ('=','<','≤','>','≥')),
    value_numeric   numeric,
    value_decimals  smallint CHECK (value_decimals >= 0),
    qualitative     text,
    unit            text REFERENCES unit,
    target_numeric  numeric,
    target_decimals smallint CHECK (target_decimals >= 0),
    target_type     text CHECK (target_type IN
        ('metodo_referencia','material_certificado','consenso_todos','consenso_pares','outro')),
    comparison_group text,
    n_participants  integer CHECK (n_participants >= 0),
    is_current      boolean NOT NULL DEFAULT true,
    created_at      timestamptz NOT NULL DEFAULT now(),
    created_by      text NOT NULL,
    UNIQUE (result_key_id, version_no),
    -- Coerência do modelo de valor (espelha aeq.domain.values):
    CHECK (value_kind <> 'quantitativo'
           OR (operator IS NOT NULL AND value_numeric IS NOT NULL AND value_decimals IS NOT NULL)),
    CHECK (value_kind <> 'qualitativo'
           OR (qualitative IS NOT NULL AND value_numeric IS NULL AND operator IS NULL)),
    CHECK (value_kind <> 'ausente'
           OR (value_numeric IS NULL AND operator IS NULL AND qualitative IS NULL)),
    -- Casas decimais coerentes com o número guardado:
    CHECK (value_numeric IS NULL OR scale(value_numeric) = value_decimals),
    CHECK (target_numeric IS NULL OR scale(target_numeric) = target_decimals)
);
-- No máximo UMA versão vigente por resultado.
CREATE UNIQUE INDEX result_version_one_current ON result_version (result_key_id) WHERE is_current;

-- Valores de uma versão são imutáveis; só a passagem de vigente → não vigente é permitida.
CREATE FUNCTION aeq.result_version_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Versões de resultados não podem ser apagadas'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF (to_jsonb(NEW) - 'is_current') IS DISTINCT FROM (to_jsonb(OLD) - 'is_current')
       OR (OLD.is_current = false AND NEW.is_current = true) THEN
        RAISE EXCEPTION 'Só é permitido retirar a vigência de uma versão (correcção = nova versão)'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER result_version_guard BEFORE UPDATE OR DELETE ON result_version
    FOR EACH ROW EXECUTE FUNCTION aeq.result_version_guard();

-- Evento de correcção: liga versão anterior e nova, com autor e motivo obrigatórios.
CREATE TABLE correction_event (
    id               bigserial PRIMARY KEY,
    from_version_id  bigint NOT NULL REFERENCES result_version,
    to_version_id    bigint NOT NULL UNIQUE REFERENCES result_version,
    kind             text NOT NULL CHECK (kind IN
        ('revisao_humana','correccao_oficial','reimportacao','normalizacao')),
    reason           text NOT NULL CHECK (length(trim(reason)) >= 5),
    author           text NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    CHECK (from_version_id <> to_version_id)
);
CREATE TRIGGER correction_event_immutable BEFORE UPDATE OR DELETE ON correction_event
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- ===========================================================================================
-- Avaliações
-- ===========================================================================================
CREATE TABLE evaluation (
    id                 bigserial PRIMARY KEY,
    result_version_id  bigint NOT NULL REFERENCES result_version,
    criterion_source   text NOT NULL CHECK (criterion_source IN
        ('organizador','Rili-BÄK','CLIA','variabilidade biológica','estado da arte','interno')),
    metric             text NOT NULL CHECK (metric IN ('D%','z','z''','zeta','En','SDI','S','grau')),
    reported_numeric   numeric,                    -- valor publicado pelo organizador (com sinal)
    recomputed_numeric numeric,                    -- valor recalculado internamente (com sinal)
    reconciliation     text CHECK (reconciliation IN ('coerente','incoerente','não verificável')),
    outcome            text NOT NULL CHECK (outcome IN
        ('aceitavel','alerta','inaceitavel','nao_avaliado','nao_aplicavel')),
    rule_version       text NOT NULL,
    is_current         boolean NOT NULL DEFAULT true,
    created_at         timestamptz NOT NULL DEFAULT now()
);
-- Uma avaliação vigente por (versão, critério, métrica): impede multiplicação no reporting.
CREATE UNIQUE INDEX evaluation_one_current
    ON evaluation (result_version_id, criterion_source, metric) WHERE is_current;

-- ===========================================================================================
-- Casos (investigação / CAPA)
-- ===========================================================================================
CREATE TABLE investigation_case (
    id                bigserial PRIMARY KEY,
    opened_at         timestamptz NOT NULL DEFAULT now(),
    opened_by         text NOT NULL,
    status            text NOT NULL DEFAULT 'aberto' CHECK (status IN
        ('aberto','em_investigacao','accao_definida','verificacao_eficacia','fechado')),
    category          text CHECK (category IN
        ('analítica/metodológica','administrativa/processual','externa ao laboratório','indeterminada')),
    subcategory       text,
    root_cause        text,
    patient_impact    text,                        -- avaliação de impacto desde a última AEQ OK
    owner             text,
    due_date          date,
    closed_at         timestamptz,
    closed_by         text,
    CHECK ((status = 'fechado') = (closed_at IS NOT NULL)),
    CHECK (status <> 'fechado' OR category IS NOT NULL)
);

CREATE TABLE case_result (
    case_id       bigint NOT NULL REFERENCES investigation_case,
    result_key_id bigint NOT NULL REFERENCES result_key,
    PRIMARY KEY (case_id, result_key_id)
);

CREATE TABLE case_action (
    id            bigserial PRIMARY KEY,
    case_id       bigint NOT NULL REFERENCES investigation_case,
    kind          text NOT NULL CHECK (kind IN ('correctiva','preventiva','imediata','verificacao')),
    description   text NOT NULL,
    owner         text NOT NULL,
    due_date      date,
    done_at       timestamptz,
    effective     boolean
);

-- ===========================================================================================
-- Auditoria (append-only)
-- ===========================================================================================
CREATE TABLE audit_log (
    id          bigserial PRIMARY KEY,
    at          timestamptz NOT NULL DEFAULT now(),
    actor       text NOT NULL,
    action      text NOT NULL,
    entity      text NOT NULL,
    entity_id   text NOT NULL,
    details     jsonb NOT NULL DEFAULT '{}'
);
CREATE TRIGGER audit_log_immutable BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- ===========================================================================================
-- Invariante I4 na base: dois analitos protegidos nunca partilham o mesmo nome no organizador
-- dentro do mesmo programa, e um mapeamento não pode ser trocado de um para o outro.
-- ===========================================================================================
CREATE FUNCTION aeq.analyte_mapping_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.analyte_code <> OLD.analyte_code AND EXISTS (
        SELECT 1 FROM aeq.protected_analyte_pair p
        WHERE (p.code_a, p.code_b) IN ((LEAST(OLD.analyte_code, NEW.analyte_code),
                                        GREATEST(OLD.analyte_code, NEW.analyte_code)))
    ) THEN
        RAISE EXCEPTION 'Mapeamento entre analitos protegidos (% → %) recusado',
            OLD.analyte_code, NEW.analyte_code USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER analyte_mapping_guard BEFORE UPDATE ON analyte_mapping
    FOR EACH ROW EXECUTE FUNCTION aeq.analyte_mapping_guard();

-- ===========================================================================================
-- Vistas de reporting (grão declarado)
-- ===========================================================================================
CREATE VIEW v_result_current AS
SELECT rk.id AS result_key_id, rk.scheme_id, rk.round_label, rk.sample_label, rk.analyte_code,
       rk.instrument_id, rk.applicability,
       rv.id AS result_version_id, rv.version_no, rv.status, rv.value_kind, rv.operator,
       rv.value_numeric, rv.value_decimals, rv.qualitative, rv.unit,
       rv.target_numeric, rv.target_type, rv.comparison_group, rv.n_participants,
       rv.raw_result_id
FROM result_key rk
JOIN result_version rv ON rv.result_key_id = rk.id AND rv.is_current;
COMMENT ON VIEW v_result_current IS 'Grão: 1 linha por result_key (versão vigente).';

CREATE VIEW v_evaluation_current AS
SELECT r.*, e.criterion_source, e.metric, e.reported_numeric, e.recomputed_numeric,
       e.reconciliation, e.outcome, e.rule_version
FROM v_result_current r
JOIN evaluation e ON e.result_version_id = r.result_version_id AND e.is_current;
COMMENT ON VIEW v_evaluation_current IS
    'Grão: 1 linha por (result_key, criterion_source, metric) vigentes.';

-- Dados de referência obrigatórios
INSERT INTO analyte (code, name) VALUES (185, 'beta-hCG total'), (3784, 'beta-hCG livre');
INSERT INTO protected_analyte_pair VALUES
    (185, 3784, 'beta-hCG total e livre são analitos distintos (invariante I4)');
