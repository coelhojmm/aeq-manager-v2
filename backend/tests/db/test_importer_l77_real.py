"""L77 (Basic blood count) 2025 reais: 1 resultado por analisador (requer AEQ_REAL_PDF_DIR_L77)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import psycopg
import pytest

from aeq.services.importer import import_labquality_pdf

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L77")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L77 não definido")


def test_l77_um_resultado_por_analisador(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    ids = {}
    for nr, serial in (("CRL-511", "13034"), ("CRL-512", "13036"), ("CRL-513", "13038")):
        row = conn.execute(
            "INSERT INTO instrument (internal_number, model, serial_number, serial_key) "
            "VALUES (%s, 'XR-10', %s, %s) RETURNING id",
            (nr, serial, serial),
        ).fetchone()
        assert row is not None
        ids[nr] = int(row[0])
    outs = [
        import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
        for p in sorted(Path(PDF_DIR or ".").glob("*.pdf"))
    ]
    # 4 rondas × 3 analisadores × 10 parâmetros × 2 amostras; Patient-* (por decidir) só no RAW
    assert sum(o.projected for o in outs) == 240
    assert sum(o.not_projected for o in outs) == 0
    per = dict(
        conn.execute("SELECT instrument_id, count(*) FROM v_result_current GROUP BY 1").fetchall()
    )
    assert per == {ids["CRL-511"]: 80, ids["CRL-512"]: 80, ids["CRL-513"]: 80}
    # Leucócitos 25/6 S002: os três valores coexistem na mesma amostra
    vals = {
        int(r[0]): str(r[1])
        for r in conn.execute(
            "SELECT instrument_id, value_numeric FROM v_result_current "
            "WHERE analyte_code = 368 AND round_label = '25/6' AND sample_label = 'S002'"
        )
    }
    assert vals == {ids["CRL-511"]: "8.4", ids["CRL-512"]: "11.5", ids["CRL-513"]: "13.2"}
    units = {
        r[0]
        for r in conn.execute("SELECT DISTINCT unit FROM v_result_current WHERE unit IS NOT NULL")
    }
    assert {"10^9/l", "10^12/l", "fl", "pg", "g/l", "%"} <= units
    # Plaquetas S002: o organizador escreve «x109E/l» (sem sobrescrito) → 10^9/l (parser 1.2.1).
    assert conn.execute(
        "SELECT count(*) FROM v_result_current WHERE value_kind = 'quantitativo' AND unit IS NULL"
    ).fetchone() == (0,)


def test_rdw_so_frente_ao_peer(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    """RDW-CV/SD nunca se comparam com «todos» (decisão de 17/12/2026) e ficam assinalados."""
    from aeq.services.evaluator import SO_PEER_FLAG, evaluate_current

    for p in sorted(Path(PDF_DIR or ".").glob("*.pdf")):
        import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
    config = Path(__file__).resolve().parents[3] / "config"
    evaluate_current(
        conn,
        criteria_path=config / "criterios_desempenho_2026-12-17.csv",
        eta_path=config / "eta" / "eta_limites_2026-12-17_v2.csv",
        actor="teste",
    )
    rows = conn.execute(
        "SELECT d.decision_group, d.comparison_flags, d.justification, d.eta_pct "
        "FROM v_decision_current d WHERE d.analyte_code IN (102503, 103503)"
    ).fetchall()
    assert rows and all(g is None for g, *_ in rows)
    assert all(SO_PEER_FLAG in f and "[só frente ao peer group]" in j for _, f, j, _ in rows)
    assert {str(e) for *_, e in rows} == {"3.8"}


def test_alvo_mostrado_e_o_do_grupo_da_decisao(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    """Peer n<10 → decisão frente a «todos»: o relatório mostra a média de todos os métodos (e não
    o alvo do peer) ao lado do BIAS% (correcção de 18/12/2026; L77 25/3 S001 CRL-511)."""
    from datetime import date

    from aeq.services.evaluator import evaluate_current
    from aeq.services.period_report import period_report
    from aeq.services.report import set_treatment_date

    for nr, serial in (("CRL-511", "13034"), ("CRL-512", "13036"), ("CRL-513", "13038")):
        conn.execute(
            "INSERT INTO instrument (internal_number, model, serial_number, serial_key) "
            "VALUES (%s, 'XR-10', %s, %s)",
            (nr, serial, serial),
        )
    for p in sorted(Path(PDF_DIR or ".").glob("*.pdf")):
        import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
    config = Path(__file__).resolve().parents[3] / "config"
    evaluate_current(
        conn,
        criteria_path=config / "criterios_desempenho_2026-12-17.csv",
        eta_path=config / "eta" / "eta_limites_2026-12-17_v2.csv",
        actor="teste",
    )
    row = conn.execute("SELECT id FROM scheme WHERE code='L77'").fetchone()
    assert row is not None
    set_treatment_date(
        conn, scheme_id=int(row[0]), round_label="25/3", treated_on=date(2025, 4, 15), actor="t"
    )
    rep = period_report(
        conn, date_from=date(2025, 1, 1), date_to=date(2025, 12, 31), analyte_codes=[4]
    )
    todos = [r for r in rep["resultados"] if r["frente_a"] == "todos"]
    assert todos, "esperava resultados de leucócitos decididos frente a «todos»"
    for r in todos:
        assert r["alvo"] != r["alvo_organizador"]
        # BIAS% coerente com o alvo mostrado (arredondamento a 0,1 %).
        calc = (r["resultado"] - r["alvo"]) / r["alvo"] * 100
        assert abs(calc - r["bias_pct"]) < 0.1
