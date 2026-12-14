"""Fixtures de base de dados para testes de integração.

Requer um PostgreSQL acessível em AEQ_TEST_ADMIN_URL (ex.: postgresql://aeq@/postgres?host=/tmp&port=5433).
Cada sessão de testes cria uma base descartável, aplica as migrações e apaga-a no fim.
Se a variável não existir, os testes de base de dados são saltados (e o CI fornece-a).
"""

from __future__ import annotations

import os
import subprocess
import uuid
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest

ADMIN_URL = os.environ.get("AEQ_TEST_ADMIN_URL")


def _with_db(url: str, dbname: str) -> str:
    base, _, query = url.partition("?")
    base = base.rsplit("/", 1)[0] + "/" + dbname
    return base + ("?" + query if query else "")


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    if not ADMIN_URL:
        pytest.skip("AEQ_TEST_ADMIN_URL não definido — testes de base de dados saltados")
    name = f"aeq_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    url = _with_db(ADMIN_URL, name)
    env = {
        **os.environ,
        "AEQ_DATABASE_URL": url.replace("postgresql://", "postgresql+psycopg://", 1),
    }
    subprocess.run(["alembic", "upgrade", "head"], check=True, env=env, capture_output=True)
    try:
        yield url
    finally:
        with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


@pytest.fixture
def conn(database_url: str) -> Iterator[psycopg.Connection[Any]]:
    """Ligação numa transacção revertida no fim de cada teste (isolamento)."""
    with psycopg.connect(database_url) as c:
        c.execute("SET search_path TO aeq")
        yield c
        c.rollback()


@pytest.fixture
def seed(conn: psycopg.Connection[Any]) -> dict[str, int]:
    """Dados mínimos sintéticos: organizador, programa, analito, unidade, documento, RAW."""
    ids: dict[str, int] = {}
    ids["provider"] = conn.execute(
        "INSERT INTO provider (code, name) VALUES ('TESTE', 'Organizador sintético') RETURNING id"
    ).fetchone()[0]  # type: ignore[index]
    ids["scheme"] = conn.execute(
        "INSERT INTO scheme (provider_id, code, name) VALUES (%s, 'S1', 'Programa sintético') "
        "RETURNING id",
        (ids["provider"],),
    ).fetchone()[0]  # type: ignore[index]
    conn.execute("INSERT INTO analyte (code, name) VALUES (1, 'Glucose (sintético)')")
    conn.execute("INSERT INTO unit (code) VALUES ('mmol/L')")
    ids["document"] = conn.execute(
        "INSERT INTO document (sha256, original_name, storage_uri, source) "
        "VALUES (%s, 'teste.pdf', 'mem://teste.pdf', 'upload') RETURNING id",
        ("a" * 64,),
    ).fetchone()[0]  # type: ignore[index]
    ids["run"] = conn.execute(
        "INSERT INTO extraction_run (document_id, parser_id, parser_version, contract_version, "
        "method, status) VALUES (%s, 'teste', '1', '1', 'deterministico', 'ok') RETURNING id",
        (ids["document"],),
    ).fetchone()[0]  # type: ignore[index]
    ids["raw"] = conn.execute(
        "INSERT INTO raw_result (extraction_run_id, page, sample_label, provider_analyte, "
        "result_literal, unit_literal, target_literal) "
        "VALUES (%s, 1, 'A', 'Glucose', '5,30', 'mmol/L', '5,00') RETURNING id",
        (ids["run"],),
    ).fetchone()[0]  # type: ignore[index]
    ids["key"] = conn.execute(
        "INSERT INTO result_key (scheme_id, round_label, sample_label, analyte_code) "
        "VALUES (%s, '2026-1', 'A', 1) RETURNING id",
        (ids["scheme"],),
    ).fetchone()[0]  # type: ignore[index]
    return ids
