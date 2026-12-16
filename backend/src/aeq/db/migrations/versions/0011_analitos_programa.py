"""Analitos inscritos por programa; código interno pode agrupar programas do organizador.

Revision ID: 0011
Revises: 0010
"""

from pathlib import Path

from alembic import op

revision = "0011"
down_revision = "0010"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0011_analitos_programa.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # Só reversível enquanto nenhum código interno estiver partilhado entre programas.
    op.execute(
        """
        SET search_path TO aeq;
        DROP TABLE scheme_analyte;
        DROP TRIGGER scheme_code_guard ON scheme;
        DROP FUNCTION aeq.scheme_code_guard();
        DROP INDEX scheme_internal_code;
        CREATE UNIQUE INDEX scheme_internal_code ON scheme (upper(code)) WHERE code IS NOT NULL;
        ALTER TABLE scheme ADD CONSTRAINT scheme_provider_id_code_key UNIQUE (provider_id, code);
        ALTER TABLE catalog_load DROP CONSTRAINT catalog_load_kind_check;
        ALTER TABLE catalog_load ADD CONSTRAINT catalog_load_kind_check
            CHECK (kind IN ('core_analysis', 'equipment', 'equipment_registry', 'eqa_catalog'))
            NOT VALID;
        """
    )
