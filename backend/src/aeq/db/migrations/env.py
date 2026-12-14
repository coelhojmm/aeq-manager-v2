"""Ambiente Alembic. O URL da base vem de AEQ_DATABASE_URL (sem segredos no repositório)."""

import os

from alembic import context
from sqlalchemy import create_engine

url = os.environ.get("AEQ_DATABASE_URL")
if not url:
    raise RuntimeError("Defina AEQ_DATABASE_URL, ex.: postgresql+psycopg://aeq@localhost/aeq")

engine = create_engine(url)
with engine.begin() as connection:
    context.configure(connection=connection, version_table_schema="public")
    with context.begin_transaction():
        context.run_migrations()
