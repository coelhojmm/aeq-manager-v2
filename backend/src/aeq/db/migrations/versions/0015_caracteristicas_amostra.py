"""Características das amostras AEQ (descrição do material) por programa, ronda e amostra.

Revision ID: 0015
Revises: 0014
"""

from pathlib import Path

from alembic import op

revision = "0015"
down_revision = "0014"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0015_caracteristicas_amostra.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("SET search_path TO aeq; DROP VIEW v_sample_info_current; DROP TABLE sample_info;")
