"""Metadados do valor-alvo (atribuição, incerteza, rastreabilidade, comutabilidade).

Revision ID: 0008
Revises: 0007
"""

from pathlib import Path

from alembic import op

revision = "0008"
down_revision = "0007"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0008_metadados_alvo.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "ALTER TABLE aeq.result_version DROP COLUMN target_assignment, DROP COLUMN target_u, "
        "DROP COLUMN target_u_basis, DROP COLUMN target_traceability, "
        "DROP COLUMN commutability, DROP COLUMN target_u_negligible"
    )
