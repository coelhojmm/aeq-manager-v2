"""Gestão de equipamentos na aplicação: histórico manual, origem 'manual', eliminação lógica.

Revision ID: 0009
Revises: 0008
"""

from pathlib import Path

from alembic import op

revision = "0009"
down_revision = "0008"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0009_gestao_equipamentos.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        SET search_path TO aeq;
        CREATE OR REPLACE FUNCTION instruments_in_service(p_number text, p_on date)
        RETURNS SETOF instrument LANGUAGE sql STABLE AS $f$
            SELECT * FROM aeq.instrument
            WHERE internal_number = p_number AND active
              AND (service_start IS NULL OR service_start <= p_on)
              AND (service_end IS NULL OR service_end > p_on)
        $f$;
        ALTER TABLE instrument DROP CONSTRAINT instrument_deleted_consistent,
            DROP COLUMN deleted_at, DROP COLUMN deleted_by, DROP COLUMN deleted_reason;
        ALTER TABLE instrument DROP CONSTRAINT instrument_source_check;
        ALTER TABLE instrument ADD CONSTRAINT instrument_source_check
            CHECK (source IN ('csv', 'plano')) NOT VALID;
        ALTER TABLE instrument_history DROP CONSTRAINT instrument_history_origin,
            DROP COLUMN changed_by, DROP COLUMN reason;
        """
    )
