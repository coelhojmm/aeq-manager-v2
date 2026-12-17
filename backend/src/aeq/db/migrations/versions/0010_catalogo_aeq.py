"""Catálogo AEQ: organizadores, centros, programas alargados, inscrições anuais, histórico.

Revision ID: 0010
Revises: 0009
"""

from pathlib import Path

from alembic import op

revision = "0010"
down_revision = "0009"

SQL = Path(__file__).resolve().parents[2] / "sql" / "0010_catalogo_aeq.sql"

_SCHEME_COLS = (
    "org_code, org_code_by_lab, distributor_id, distributor_code, centre_id, centre_inferred, "
    "centre_note, group_name, name_pt, name_short, language, area, rounds_per_year, "
    "rounds_text, samples_text, parameters_text, examinations_en, accreditation, "
    "accreditation_text, results_per_set, eqa3, poct, notes, responsible, website, "
    "legend_mark, source_text, source, active, created_at, updated_at, created_load_id, "
    "updated_load_id"
)


def upgrade() -> None:
    op.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # Só reversível enquanto não houver programas sem código interno (NOT NULL volta).
    drops = ", ".join(f"DROP COLUMN {c.strip()}" for c in _SCHEME_COLS.split(","))
    op.execute(
        f"""
        SET search_path TO aeq;
        DROP TABLE scheme_history;
        DROP TABLE scheme_enrolment;
        DROP TRIGGER scheme_no_delete ON scheme;
        DROP INDEX scheme_org_code;
        ALTER TABLE scheme {drops};
        DROP INDEX scheme_internal_code;
        ALTER TABLE scheme ALTER COLUMN code SET NOT NULL;
        DROP TABLE eqa_centre;
        DROP TRIGGER provider_no_delete ON provider;
        ALTER TABLE provider DROP COLUMN country, DROP COLUMN website, DROP COLUMN notes,
            DROP COLUMN active, DROP COLUMN created_at, DROP COLUMN updated_at;
        ALTER TABLE catalog_load DROP CONSTRAINT catalog_load_kind_check;
        ALTER TABLE catalog_load ADD CONSTRAINT catalog_load_kind_check
            CHECK (kind IN ('core_analysis', 'equipment', 'equipment_registry')) NOT VALID;
        """
    )
