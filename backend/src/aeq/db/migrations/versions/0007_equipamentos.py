"""Equipamentos do CORE (instrument alargado), histórico e plano de acompanhamento.

Revision ID: 0007
Revises: 0006
"""

from pathlib import Path

from alembic import op

revision = "0007"
down_revision = "0006"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0007_equipamentos.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        SET search_path TO aeq;
        DROP VIEW v_instrument_plan_current;
        DROP TABLE instrument_plan;
        DROP TABLE instrument_history;
        DROP TRIGGER instrument_no_delete ON instrument;
        ALTER TABLE instrument DROP COLUMN designation, DROP COLUMN location_note,
            DROP COLUMN lcin_code, DROP COLUMN brand, DROP COLUMN asset_number, DROP COLUMN notes,
            DROP COLUMN aeq_relevant, DROP COLUMN created_at, DROP COLUMN updated_at,
            DROP COLUMN created_load_id, DROP COLUMN updated_load_id;
        ALTER TABLE catalog_load DROP CONSTRAINT catalog_load_kind_check;
        ALTER TABLE catalog_load ADD CONSTRAINT catalog_load_kind_check
            CHECK (kind IN ('core_analysis')) NOT VALID;  -- cargas antigas ficam (imutáveis)
        """
    )
