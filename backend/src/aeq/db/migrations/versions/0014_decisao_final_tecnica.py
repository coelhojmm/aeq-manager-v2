"""Decisão final após avaliação técnica (camada auditável sobre a decisão automática).

Revision ID: 0014
Revises: 0013
"""

from pathlib import Path

from alembic import op

revision = "0014"
down_revision = "0013"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0014_decisao_final_tecnica.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "SET search_path TO aeq; DROP VIEW v_technical_review_current; "
        "DROP TABLE technical_review; DROP FUNCTION aeq.technical_review_guard();"
    )
