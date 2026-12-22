"""Importação e avaliação do L4 (Ammonium ion, LQ 2105) reais, rondas 25/1–25/3 e 26/1–26/2.

Requer AEQ_REAL_PDF_DIR_L4 (PDFs fora do Git); sem a variável o teste é saltado.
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

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L4")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L4 não definido")
CONFIG = Path(__file__).resolve().parents[3] / "config"

# (ronda, amostra) → resultado, alvo, transcritos dos PDFs
EXPECTED = {
    ("25/1", "S001"): ("24.8", "27.1"),
    ("25/1", "S002"): ("71.8", "67.8"),
    ("25/2", "S001"): ("115.3", "108.6"),
    ("25/2", "S002"): ("201.5", "186.6"),
    ("25/3", "S001"): ("68.5", "68.9"),
    ("25/3", "S002"): ("118.3", "111.8"),
    ("26/1", "S001"): ("35.5", "26.5"),
    ("26/1", "S002"): ("73.8", "67.4"),
    ("26/2", "S001"): ("110.9", "107.6"),
    ("26/2", "S002"): ("184.3", "186.2"),
}


def _pdfs() -> list[Path]:
    return sorted(Path(PDF_DIR or ".").glob("*.pdf"))


def test_l4_2025_2026(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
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
        "r.target_numeric, r.unit, d.outcome, d.comparison_group "
        "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
        "JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current"
    ).fetchall()
    assert {(r[2], r[3]): (r[4], r[5]) for r in rows} == {
        k: (Decimal(v), Decimal(t)) for k, (v, t) in EXPECTED.items()
    }
    assert {(r[0], r[1], r[6], r[8]) for r in rows} == {("L4", 783, "µmol/l", "peer")}
    # 26/1 S001: BIAS 34,1% > ETa 30%, mas z 2,48 < 3 → aceitável (critério de consenso).
    assert {r[7] for r in rows} == {"aceitavel"}


def test_historico_coerente_entre_relatorios() -> None:
    """A mesma ronda impressa em relatórios diferentes tem de trazer os mesmos valores."""
    seen: dict[tuple[str, str], tuple[str | None, ...]] = {}
    for p in _pdfs():
        for h in parse_pdf(p).pages[0].history:
            row = (h.target_literal, h.result_literal, h.diff_pct_literal, h.z_literal)
            assert seen.setdefault((h.round_label, h.sample_label), row) == row
    assert set(EXPECTED) <= set(seen)
