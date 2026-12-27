-- AEQ Manager 2.0 — migração 0016: comentários e notas editáveis com registo (27/12/2026)
--
-- Pedido de José Coelho: os comentários devem poder ser editados, ficando registado quem editou
-- e quando. Mantém-se o princípio de nada se perder: editar cria uma versão nova que substitui
-- a anterior (supersedes_id); a versão antiga continua na tabela e vê-se no ecrã.
SET search_path TO aeq;

ALTER TABLE result_comment ADD COLUMN event_date date;
COMMENT ON COLUMN result_comment.event_date IS
    'Data do facto comentado (ex.: contacto com o fabricante); NULL = data do registo';

ALTER TABLE case_note ADD COLUMN supersedes_id bigint REFERENCES case_note;
COMMENT ON TABLE case_note IS
    'Registo de evolução do caso; editar = nova versão que substitui a anterior';

-- Uma versão só pode ser substituída uma vez (duas edições simultâneas não criam ramos).
CREATE UNIQUE INDEX result_comment_supersedes ON result_comment (supersedes_id)
    WHERE supersedes_id IS NOT NULL;
CREATE UNIQUE INDEX case_note_supersedes ON case_note (supersedes_id)
    WHERE supersedes_id IS NOT NULL;
CREATE INDEX result_comment_key ON result_comment (result_key_id, id);
CREATE INDEX case_result_key ON case_result (result_key_id);

CREATE OR REPLACE VIEW v_result_comment_current AS
SELECT c.*
FROM result_comment c
WHERE NOT EXISTS (SELECT 1 FROM result_comment n WHERE n.supersedes_id = c.id);

CREATE VIEW v_case_note_current AS
SELECT c.*
FROM case_note c
WHERE NOT EXISTS (SELECT 1 FROM case_note n WHERE n.supersedes_id = c.id);
COMMENT ON VIEW v_case_note_current IS 'Grão: notas de caso não substituídas';
