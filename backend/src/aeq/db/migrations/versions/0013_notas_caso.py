"""Registo de evolução do caso (notas datadas, só de acrescento).

Revision ID: 0013
Revises: 0012
"""

from pathlib import Path

from alembic import op

revision = "0013"
down_revision = "0012"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0013_notas_caso.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("SET search_path TO aeq; DROP TABLE case_note;")
