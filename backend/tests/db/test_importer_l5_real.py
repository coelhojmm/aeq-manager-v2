"""Importação e avaliação do L5 (Bile acids, LQ 2520) reais, rondas 25/1–25/2 e 26/1–26/2.

Requer AEQ_REAL_PDF_DIR_L5 (PDFs fora do Git); sem a variável o teste é saltado.
O peer group tem n=2 e o organizador não publica z: a decisão é frente a «todos os métodos».
"""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest

from aeq.extraction.labquality import parse_pdf
from aeq.services.evaluator import evaluate_current
from aeq.services.importer import import_labquality_pdf

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L5")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L5 não definido")
CONFIG = Path(__file__).resolve().parents[3] / "config"

# (ronda, amostra) → resultado, alvo do peer, média e SD de «todos», transcritos dos PDFs
EXPECTED = {
    ("25/1", "S001"): ("28.3", "26.8", "26.1", "2.3"),
    ("25/1", "S002"): ("86.7", "82.3", "78.8", "3.8"),
    ("25/2", "S001"): ("5.4", "6.1", "5.6", "0.9"),
    ("25/2", "S002"): ("39.5", "48.4", "37.6", "3.2"),
    ("26/1", "S001"): ("19.8", "16.7", "15.2", "2.0"),
    ("26/1", "S002"): ("41.2", "42.7", "39.5", "3.6"),
    ("26/2", "S001"): ("7.0", "7.1", "7.8", "1.0"),
    ("26/2", "S002"): ("24.2", "25.3", "24.6", "3.5"),
}


def _pdfs() -> list[Path]:
    return sorted(Path(PDF_DIR or ".").glob("*.pdf"))


def test_l5_2025_2026(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    for p in _pdfs():
        out = import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
        assert (out.status, out.projected, out.warnings) == ("importado", 2, [])
    evaluate_current(
        conn,
        criteria_path=CONFIG / "criterios_desempenho_2026-12-17.csv",
        eta_path=CONFIG / "eta" / "eta_limites_2026-12-17_v2.csv",
        actor="teste",
    )
    rows = conn.execute(
        "SELECT s.code, r.analyte_code, r.round_label, r.sample_label, r.value_numeric, "
        "r.target_numeric, r.unit, d.outcome, d.comparison_group, d.eta_pct, d.sdi_limit, "
        "d.bias_pct, d.sdi "
        "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
        "JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current"
    ).fetchall()
    assert {(r[2], r[3]): (r[4], r[5]) for r in rows} == {
        k: (Decimal(v), Decimal(t)) for k, (v, t, _, _) in EXPECTED.items()
    }
    assert {(r[0], r[1], r[6], r[8]) for r in rows} == {("L5", 792, "µmol/l", "todos")}
    # ETa: menor valor entre níveis (20 % e 15 %).
    assert {(r[9], r[10]) for r in rows} == {(Decimal("15.0"), Decimal("3.0"))}
    for r in rows:
        value, _, mean, sd = (Decimal(v) for v in EXPECTED[(r[2], r[3])])
        assert float(r[11]) == pytest.approx(float((value - mean) / mean * 100), abs=0.01)
        assert float(r[12]) == pytest.approx(float((value - mean) / sd), abs=0.01)
    # 26/1 S001: BIAS 30,3 % > ETa 15 %, mas SDI 2,30 < 3 → aceitável (critério de consenso).
    assert {r[7] for r in rows} == {"aceitavel"}


def test_historico_coerente_entre_relatorios() -> None:
    """A mesma ronda impressa em relatórios diferentes tem de trazer os mesmos valores."""
    seen: dict[tuple[str, str], tuple[str | None, ...]] = {}
    for p in _pdfs():
        for h in parse_pdf(p).pages[0].history:
            row = (h.target_literal, h.result_literal, h.diff_pct_literal, h.z_literal)
            assert seen.setdefault((h.round_label, h.sample_label), row) == row
    assert set(EXPECTED) <= set(seen)
