"""Importação e avaliação do L6 (ECA, LQ 2210) reais, rondas 25/1 e 26/1.

Requer AEQ_REAL_PDF_DIR_L6 (PDFs fora do Git); sem a variável o teste é saltado.
O peer group tem n de 1 a 4 e o organizador não publica z: a decisão é frente a «todos os métodos».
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
from aeq.services.unit_fix import normalize_missing_unit

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L6")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L6 não definido")
CONFIG = Path(__file__).resolve().parents[3] / "config"

# (ronda, amostra) → resultado, alvo do peer, média, SD e n de «todos», transcritos dos PDFs
EXPECTED: dict[tuple[str, str], tuple[str, str | None, str, str, int]] = {
    ("25/1", "S001"): ("95.40", "102.98", "102.06", "14.82", 25),
    ("25/1", "S002"): ("61.40", "68.28", "68.11", "10.56", 25),
    ("26/1", "S001"): ("7.50", None, "7.86", "3.58", 14),
    ("26/1", "S002"): ("57.30", "58.33", "64.42", "8.00", 28),
}


def _pdfs() -> list[Path]:
    return sorted(Path(PDF_DIR or ".").glob("*.pdf"))


def test_l6_2025_2026(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    for p in _pdfs():
        out = import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
        assert (out.status, out.projected, out.warnings) == ("importado", 2, [])
    # 26/1 S001: grupo com n=1, sem estatística nem unidade; a unidade só vem em «todos».
    fixed = normalize_missing_unit(
        conn,
        scheme_code="L6",
        analyte_code=294,
        unit="U/l",
        reason="Unidade impressa na linha «All methods»",
        actor="teste",
    )
    assert len(fixed) == 1
    evaluate_current(
        conn,
        criteria_path=CONFIG / "criterios_desempenho_2026-12-17.csv",
        eta_path=CONFIG / "eta" / "eta_limites_2026-12-17_v2.csv",
        actor="teste",
    )
    rows = conn.execute(
        "SELECT s.code, r.analyte_code, r.round_label, r.sample_label, r.value_numeric, "
        "r.target_numeric, r.unit, d.outcome, d.comparison_group, d.eta_pct, d.sdi_limit, "
        "d.bias_pct, d.sdi, d.group_n "
        "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
        "JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current"
    ).fetchall()
    assert {(r[2], r[3]): (r[4], r[5]) for r in rows} == {
        k: (Decimal(v), Decimal(t) if t else None) for k, (v, t, _, _, _) in EXPECTED.items()
    }
    assert {(r[0], r[1], r[6], r[8]) for r in rows} == {("L6", 294, "U/l", "todos")}
    assert {(r[9], r[10]) for r in rows} == {(Decimal("55.0"), Decimal("3.0"))}
    for r in rows:
        value, _, mean, sd, n = EXPECTED[(r[2], r[3])]
        diff = Decimal(value) - Decimal(mean)
        assert float(r[11]) == pytest.approx(float(diff / Decimal(mean) * 100), abs=0.01)
        assert float(r[12]) == pytest.approx(float(diff / Decimal(sd)), abs=0.01)
        assert r[13] == n
    assert {r[7] for r in rows} == {"aceitavel"}


def test_historico_coerente_entre_relatorios() -> None:
    """A mesma ronda impressa em relatórios diferentes tem de trazer os mesmos valores."""
    seen: dict[tuple[str, str], tuple[str | None, ...]] = {}
    for p in _pdfs():
        for h in parse_pdf(p).pages[0].history:
            row = (h.target_literal, h.result_literal, h.diff_pct_literal, h.z_literal)
            assert seen.setdefault((h.round_label, h.sample_label), row) == row
    assert set(EXPECTED) <= set(seen)
