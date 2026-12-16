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
        DROP FUNCTION instruments_in_service(text, date);
        DROP VIEW v_instrument_plan_current;
        DROP TABLE instrument_plan;
        DROP TABLE instrument_history;
        DROP TRIGGER instrument_no_delete ON instrument;
        ALTER TABLE instrument DROP CONSTRAINT instrument_identity,
            DROP CONSTRAINT instrument_service_dates;
        ALTER TABLE instrument ADD CONSTRAINT instrument_internal_number_key
            UNIQUE (internal_number);
        ALTER TABLE instrument DROP COLUMN designation, DROP COLUMN location_note,
            DROP COLUMN lcin_code, DROP COLUMN brand, DROP COLUMN asset_number,
            DROP COLUMN notes, DROP COLUMN serial_key,
            DROP COLUMN area, DROP COLUMN line_name, DROP COLUMN robotics,
            DROP COLUMN service_start, DROP COLUMN service_end, DROP COLUMN obsolete,
            DROP COLUMN source,
            DROP COLUMN aeq_relevant, DROP COLUMN created_at, DROP COLUMN updated_at,
            DROP COLUMN created_load_id, DROP COLUMN updated_load_id;
        ALTER TABLE catalog_load DROP CONSTRAINT catalog_load_kind_check;
        ALTER TABLE catalog_load ADD CONSTRAINT catalog_load_kind_check
            CHECK (kind IN ('core_analysis')) NOT VALID;  -- cargas antigas ficam (imutáveis)
        """
    )
