-- AEQ Manager 2.0 — migração 0003: comentários, ocorrências de ensaio e histórico de casos
--
-- * result_comment: comentário por resultado (append-only; uma edição é um novo comentário
--   que substitui o anterior — o histórico fica completo).
-- * round_event: ocorrência que afecta um ensaio (ronda) inteiro ou parte dos seus analitos
--   (amostras danificadas, transporte, erro do organizador), com o efeito declarado.
-- * investigation_case passa a poder ligar-se a um ensaio sem resultado (ex.: não submissão)
--   e cada alteração do caso fica em case_history, escrito por gatilho (também com SQL manual).
SET search_path TO aeq;

CREATE TABLE result_comment (
    id             bigserial PRIMARY KEY,
    result_key_id  bigint NOT NULL REFERENCES result_key,
    text           text NOT NULL CHECK (length(trim(text)) >= 3),
    author         text NOT NULL CHECK (length(trim(author)) >= 2),
    created_at     timestamptz NOT NULL DEFAULT now(),
    supersedes_id  bigint REFERENCES result_comment
);
CREATE TRIGGER result_comment_immutable BEFORE UPDATE OR DELETE ON result_comment
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE TABLE round_event (
    id             bigserial PRIMARY KEY,
    scheme_id      integer NOT NULL REFERENCES scheme,
    round_label    text NOT NULL,
    kind           text NOT NULL CHECK (kind IN
        ('amostras_danificadas', 'transporte', 'erro_organizador', 'outra')),
    effect         text NOT NULL CHECK (effect IN
        ('so_registo', 'excluir_ronda', 'excluir_analitos')),
    analyte_codes  integer[],                      -- obrigatório se effect = excluir_analitos
    text           text NOT NULL CHECK (length(trim(text)) >= 5),
    author         text NOT NULL CHECK (length(trim(author)) >= 2),
    created_at     timestamptz NOT NULL DEFAULT now(),
    CHECK ((effect = 'excluir_analitos') = (analyte_codes IS NOT NULL
                                             AND cardinality(analyte_codes) > 0))
);
CREATE TRIGGER round_event_immutable BEFORE UPDATE OR DELETE ON round_event
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

ALTER TABLE investigation_case
    ADD COLUMN scheme_id   integer REFERENCES scheme,
    ADD COLUMN round_label text,
    ADD COLUMN description text,
    ADD CONSTRAINT case_round_pair CHECK ((scheme_id IS NULL) = (round_label IS NULL));

CREATE TABLE case_history (
    id        bigserial PRIMARY KEY,
    case_id   bigint NOT NULL,
    at        timestamptz NOT NULL DEFAULT now(),
    operation text NOT NULL,
    snapshot  jsonb NOT NULL
);
CREATE TRIGGER case_history_immutable BEFORE UPDATE OR DELETE ON case_history
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE FUNCTION aeq.case_history_write() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Casos não podem ser apagados' USING ERRCODE = 'insufficient_privilege';
    END IF;
    INSERT INTO aeq.case_history (case_id, operation, snapshot)
    VALUES (NEW.id, TG_OP, to_jsonb(NEW));
    RETURN NEW;
END $$;
CREATE TRIGGER investigation_case_history AFTER INSERT OR UPDATE ON investigation_case
    FOR EACH ROW EXECUTE FUNCTION aeq.case_history_write();
CREATE TRIGGER investigation_case_no_delete BEFORE DELETE ON investigation_case
    FOR EACH ROW EXECUTE FUNCTION aeq.case_history_write();
CREATE TRIGGER case_action_no_delete BEFORE DELETE ON case_action
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

-- Um caso fechado não volta a ser alterado (reabrir = novo caso ligado aos mesmos resultados);
-- as acções de um caso fechado também ficam congeladas.
CREATE FUNCTION aeq.case_closed_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    st text;
BEGIN
    IF TG_TABLE_NAME = 'investigation_case' THEN
        st := OLD.status;
    ELSE
        SELECT status INTO st FROM aeq.investigation_case WHERE id = NEW.case_id;
    END IF;
    IF st = 'fechado' THEN
        RAISE EXCEPTION 'Caso fechado: alteração recusada' USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER investigation_case_closed_guard BEFORE UPDATE ON investigation_case
    FOR EACH ROW EXECUTE FUNCTION aeq.case_closed_guard();
CREATE TRIGGER case_action_closed_guard BEFORE INSERT OR UPDATE ON case_action
    FOR EACH ROW EXECUTE FUNCTION aeq.case_closed_guard();

-- Comentário vigente por resultado: o mais recente que nenhum outro substituiu.
CREATE VIEW v_result_comment_current AS
SELECT c.*
FROM result_comment c
WHERE NOT EXISTS (SELECT 1 FROM result_comment n WHERE n.supersedes_id = c.id);
COMMENT ON VIEW v_result_comment_current IS
    'Grão: comentários não substituídos (vários por resultado são possíveis se não se substituírem).';
