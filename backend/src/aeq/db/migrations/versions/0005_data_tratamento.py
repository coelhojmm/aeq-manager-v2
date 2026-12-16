"""Data de tratamento de cada ensaio (ronda).

Revision ID: 0005
Revises: 0004
"""

from pathlib import Path

from alembic import op

revision = "0005"
down_revision = "0004"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0005_data_tratamento.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP VIEW aeq.v_round_treatment_current; DROP TABLE aeq.round_treatment")
