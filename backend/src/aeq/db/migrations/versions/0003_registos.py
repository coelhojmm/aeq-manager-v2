"""Comentários por resultado, ocorrências por ensaio e histórico de casos.

Revision ID: 0003
Revises: 0002
"""

from pathlib import Path

from alembic import op

revision = "0003"
down_revision = "0002"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0003_registos.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER case_action_closed_guard ON aeq.case_action; "
        "DROP TRIGGER investigation_case_closed_guard ON aeq.investigation_case; "
        "DROP FUNCTION aeq.case_closed_guard(); "
        "DROP TRIGGER case_action_no_delete ON aeq.case_action; "
        "DROP TRIGGER investigation_case_no_delete ON aeq.investigation_case; "
        "DROP TRIGGER investigation_case_history ON aeq.investigation_case; "
        "DROP FUNCTION aeq.case_history_write(); DROP TABLE aeq.case_history; "
        "DROP VIEW aeq.v_result_comment_current; "
        "ALTER TABLE aeq.investigation_case DROP CONSTRAINT case_round_pair, "
        "DROP COLUMN description, DROP COLUMN round_label, DROP COLUMN scheme_id; "
        "DROP TABLE aeq.round_event; DROP TABLE aeq.result_comment"
    )
