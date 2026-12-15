"""Decisão pelo critério do departamento, com versões das tabelas de referência.

Revision ID: 0002
Revises: 0001
"""

from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0002_decisao_departamento.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "DROP VIEW aeq.v_decision_current; DROP TABLE aeq.decision; "
        "DROP FUNCTION aeq.decision_guard(); DROP TABLE aeq.reference_table_version"
    )
