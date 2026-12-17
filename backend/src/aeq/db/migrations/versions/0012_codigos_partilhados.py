"""Códigos internos partilhados entre organizadores (excepção declarada, com motivo).

Revision ID: 0012
Revises: 0011
"""

from pathlib import Path

from alembic import op

revision = "0012"
down_revision = "0011"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0012_codigos_partilhados.sql"


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # Só reversível se nenhum código estiver de facto partilhado entre organizadores
    # (caso contrário o gatilho original rejeitaria futuras alterações a esses programas).
    op.execute(
        """
        SET search_path TO aeq;
        CREATE OR REPLACE FUNCTION aeq.scheme_code_guard() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.code IS NOT NULL AND EXISTS (
                SELECT 1 FROM aeq.scheme s
                WHERE upper(s.code) = upper(NEW.code) AND s.provider_id <> NEW.provider_id
                  AND s.id <> NEW.id) THEN
                RAISE EXCEPTION 'Código interno % já usado por outro organizador', NEW.code
                    USING ERRCODE = 'unique_violation', CONSTRAINT = 'scheme_code_other_provider';
            END IF;
            RETURN NEW;
        END $$;
        DROP TABLE scheme_code_shared;
        """
    )
