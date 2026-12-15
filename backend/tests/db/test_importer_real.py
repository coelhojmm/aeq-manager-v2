"""Importação dos PDFs reais (saltado sem AEQ_REAL_PDF_DIR; os PDFs não estão no Git)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import psycopg
import pytest

from aeq.services.importer import import_labquality_pdf

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR não definido")


def test_importa_os_seis_relatorios_de_2025(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    pdfs = sorted(Path(PDF_DIR or ".").glob("*.pdf"))
    assert len(pdfs) == 6
    outs = [import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste") for p in pdfs]
    assert all(o.status == "importado" for o in outs)
    assert sum(o.raw_rows for o in outs) == 139
    assert sum(o.outside_core for o in outs) == 6  # Apo-A2
    # AMH (L15 25/1) tem 2 linhas por amostra: ficam no RAW e não são projectadas.
    assert sum(o.not_projected for o in outs) == 2
    row = conn.execute("SELECT count(*) FROM v_result_current").fetchone()
    assert row is not None and row[0] == 131
    # 185 e 3784 coexistem e nunca se fundem.
    codes = {r[0] for r in conn.execute("SELECT DISTINCT analyte_code FROM v_result_current")}
    assert {185, 3784} <= codes
    # Reimportar é idempotente.
    again = [import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste") for p in pdfs]
    assert all(o.status == "duplicado" for o in again)


def test_avaliacao_real_de_2025(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    from aeq.services.evaluator import evaluate_current

    config = Path(__file__).resolve().parents[3] / "config"
    for p in sorted(Path(PDF_DIR or ".").glob("*.pdf")):
        import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
    out = evaluate_current(
        conn,
        criteria_path=config / "criterios_desempenho_2026-12-15.csv",
        eta_path=config / "eta" / "eta_limites_2026-12-15.csv",
        actor="teste",
    )
    # 131 projectados (2 linhas AMH por decidir): 130 aceitáveis, 1 não avaliável (hCG livre).
    assert out.outcomes == {"aceitavel": 130, "nao_avaliavel": 1}
    n_todos = conn.execute(
        "SELECT count(*) FROM v_decision_current WHERE decision_group = 'todos'"
    ).fetchone()
    assert n_todos is not None and n_todos[0] == 10
