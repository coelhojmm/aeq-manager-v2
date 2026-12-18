-- AEQ Manager 2.0 — migração 0013: registo de evolução do caso (pedido de 18/12/2026)
--
-- Notas datadas, só de acrescento: contacto com o fabricante, troca de lote, resultado do CIQ,
-- etc. Não se editam nem apagam (uma correcção é uma nova nota). Num caso fechado não se
-- acrescentam notas (o mesmo gatilho que congela as acções).
SET search_path TO aeq;

CREATE TABLE case_note (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    case_id     bigint NOT NULL REFERENCES investigation_case(id),
    text        text NOT NULL CHECK (length(btrim(text)) >= 3),
    event_date  date,
    author      text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE case_note IS 'Registo de evolução do caso (append-only)';
COMMENT ON COLUMN case_note.event_date IS
    'Data a que a nota se refere (ex.: dia do contacto com o fabricante); NULL = data do registo';
CREATE INDEX case_note_case ON case_note (case_id, id);

CREATE TRIGGER case_note_immutable BEFORE UPDATE OR DELETE ON case_note
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();
CREATE TRIGGER case_note_closed_guard BEFORE INSERT ON case_note
    FOR EACH ROW EXECUTE FUNCTION aeq.case_closed_guard();
