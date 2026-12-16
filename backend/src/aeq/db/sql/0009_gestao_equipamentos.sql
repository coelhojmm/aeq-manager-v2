-- AEQ Manager 2.0 — migração 0009: gestão de equipamentos na aplicação (página Equipamentos)
--
-- Pedido de 16/12/2026: inserir, alterar e "apagar" equipamentos na aplicação. Regras:
--   * só o perfil admin escreve; cada alteração exige motivo e fica no histórico (imutável);
--   * "apagar" = desactivar ou registar fim de serviço. Só um registo criado por engano e
--     sem resultados ligados pode ser ELIMINADO — e mesmo assim fica marcado (deleted_*),
--     escondido das listas, nunca removido fisicamente (rastreabilidade).
SET search_path TO aeq;

ALTER TABLE instrument_history
    ALTER COLUMN load_id DROP NOT NULL,
    ADD COLUMN changed_by text,
    ADD COLUMN reason     text,
    ADD CONSTRAINT instrument_history_origin CHECK (
        load_id IS NOT NULL
        OR (changed_by IS NOT NULL AND reason IS NOT NULL AND length(btrim(reason)) >= 5));

ALTER TABLE instrument DROP CONSTRAINT instrument_source_check;
ALTER TABLE instrument ADD CONSTRAINT instrument_source_check
    CHECK (source IN ('csv', 'plano', 'manual'));
ALTER TABLE instrument
    ADD COLUMN deleted_at     timestamptz,
    ADD COLUMN deleted_by     text,
    ADD COLUMN deleted_reason text,
    ADD CONSTRAINT instrument_deleted_consistent CHECK (
        (deleted_at IS NULL AND deleted_by IS NULL AND deleted_reason IS NULL)
        OR (deleted_at IS NOT NULL AND deleted_by IS NOT NULL AND deleted_reason IS NOT NULL
            AND NOT active));

CREATE OR REPLACE FUNCTION instruments_in_service(p_number text, p_on date)
RETURNS SETOF instrument LANGUAGE sql STABLE AS $$
    SELECT * FROM aeq.instrument
    WHERE internal_number = p_number AND active AND deleted_at IS NULL
      AND (service_start IS NULL OR service_start <= p_on)
      AND (service_end IS NULL OR service_end > p_on)
$$;
