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
