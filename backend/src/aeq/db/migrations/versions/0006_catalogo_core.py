"""Catálogo de análises do CORE (Edeia), cargas e histórico.

Revision ID: 0006
Revises: 0005
"""

from pathlib import Path

from alembic import op

revision = "0006"
down_revision = "0005"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0006_catalogo_core.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "DROP VIEW aeq.v_analyte_catalog; DROP TABLE aeq.core_analysis_history; "
        "DROP TABLE aeq.core_analysis; DROP TABLE aeq.catalog_load"
    )
