"""Comentários e notas editáveis, com a versão anterior, o autor e a data preservados.

Revision ID: 0016
Revises: 0015
"""

from pathlib import Path

from alembic import op

revision = "0016"
down_revision = "0015"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0016_comentarios_editaveis.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "SET search_path TO aeq; DROP VIEW v_case_note_current; "
        "DROP VIEW v_result_comment_current; "
        "DROP INDEX result_comment_supersedes; DROP INDEX case_note_supersedes; "
        "DROP INDEX result_comment_key; DROP INDEX case_result_key; "
        "ALTER TABLE case_note DROP COLUMN supersedes_id; "
        "ALTER TABLE result_comment DROP COLUMN event_date; "
        "CREATE VIEW v_result_comment_current AS SELECT c.* FROM result_comment c "
        "WHERE NOT EXISTS (SELECT 1 FROM result_comment n WHERE n.supersedes_id = c.id);"
    )
