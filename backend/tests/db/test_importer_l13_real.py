"""Importação e avaliação do L13 2025 reais (saltado sem AEQ_REAL_PDF_DIR_L13)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import psycopg
import pytest

from aeq.services.evaluator import evaluate_current
from aeq.services.importer import import_labquality_pdf

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L13")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L13 não definido")
CONFIG = Path(__file__).resolve().parents[3] / "config"


def test_l13_2025(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    for p in sorted(Path(PDF_DIR or ".").glob("*.pdf")):
        out = import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
        assert out.status == "importado" and out.projected == 9
    evaluate_current(
        conn,
        criteria_path=CONFIG / "criterios_desempenho_2026-12-17.csv",
        eta_path=CONFIG / "eta" / "eta_limites_2026-12-15.csv",
        actor="teste",
    )
    rows = conn.execute(
        "SELECT r.analyte_code, r.round_label, r.sample_label, d.outcome, d.comparison_group "
        "FROM v_result_current r JOIN decision d ON d.result_version_id = r.result_version_id "
        "AND d.is_current"
    ).fetchall()
    assert len(rows) == 45
    by = {(c, rd, s): (o, g) for c, rd, s, o, g in rows}
    # TnT 25/2 S001: BIAS 37,4% > ETa 35% e z 3,47 > 3 frente ao peer (n=31) → falha.
    assert by[(1953, "25/2", "S001")] == ("falha", "peer")
    # cTnI nunca é comparada com «todos» (métodos não harmonizados): nenhuma falha.
    tni = [v for k, v in by.items() if k[0] == 2643]
    assert len(tni) == 10 and all(g != "todos" for _, g in tni)
    assert all(o != "falha" for o, _ in tni)


def test_alvo_com_grupo_pequeno_nao_e_algoritmo_a(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    """Labquality: Algoritmo A só com n ≥ 12; com 2–11 é média após exclusão ±3SD, u = SEM."""
    for p in sorted(Path(PDF_DIR or ".").glob("*.pdf")):
        import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
    got = dict(
        conn.execute(
            "SELECT rv.n_participants >= 12, array_agg(DISTINCT rv.target_assignment) "
            "FROM v_result_current r JOIN result_version rv ON rv.id = r.result_version_id "
            "WHERE rv.n_participants >= 2 GROUP BY 1"
        ).fetchall()
    )
    assert got[True] == ["algoritmo_a_iso13528"]
    assert got[False] == ["media_apos_exclusao_3sd"]
