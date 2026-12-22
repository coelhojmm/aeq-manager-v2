"""Importação e avaliação do L18 (anticorpos anti-recetor da TSH, LQ 5913) reais, 2025–2026.

Requer AEQ_REAL_PDF_DIR_L18 (PDFs fora do Git); sem a variável o teste é saltado.
O relatório traz resultado qualitativo em todas as amostras e quantitativo só nas positivas.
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

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L18")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L18 não definido")
CONFIG = Path(__file__).resolve().parents[3] / "config"

# (ronda, amostra) → resultado, alvo, n do peer, diff% e z publicados; transcritos dos PDFs
EXPECTED: dict[tuple[str, str], tuple[str, str, int, str, str]] = {
    ("25/1", "S002"): ("36.20", "35.42", 39, "2.20", "0.97"),
    ("25/2", "S001"): ("28.90", "28.68", 40, "0.77", "0.32"),
    ("25/2", "S002"): ("8.42", "8.26", 40, "1.92", "0.30"),
    ("26/1", "S001"): ("27.60", "27.57", 43, "0.10", "0.04"),
    ("26/1", "S002"): ("11.50", "11.74", 43, "-2.08", "-0.48"),
    ("26/2", "S001"): ("5.65", "5.62", 38, "0.57", "0.07"),
}
# (ronda, amostra) → classe do laboratório, classes aceites, concordantes/total no peer e em todos;
# lidos nas imagens das páginas
QUALITATIVE: dict[tuple[str, str], tuple[str, list[str], str, str, str, str]] = {
    ("25/1", "S001"): ("Negative", ["Negative"], "39", "40", "76", "77"),
    ("25/1", "S002"): ("Positive", ["Positive"], "40", "40", "77", "77"),
    ("25/2", "S001"): ("Positive", ["Positive"], "40", "40", "70", "70"),
    ("25/2", "S002"): ("Positive", ["Positive"], "38", "40", "65", "70"),
    ("26/1", "S001"): ("Positive", ["Positive"], "44", "44", "82", "82"),
    ("26/1", "S002"): ("Positive", ["Positive"], "43", "44", "81", "82"),
    ("26/2", "S001"): ("Positive", ["Weak positive", "Positive"], "37", "38", "64", "77"),
    ("26/2", "S002"): ("Negative", ["Negative"], "38", "38", "75", "77"),
}


def _pdfs() -> list[Path]:
    return sorted(Path(PDF_DIR or ".").glob("*.pdf"))


def test_l18_2025_2026(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    raw_only = 0
    for p in _pdfs():
        out = import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
        assert (out.status, out.raw_rows) == ("importado", 2)
        assert len(out.warnings) == out.not_projected
        raw_only += out.not_projected
    assert raw_only == 2  # 25/1 S001 e 26/2 S002: negativas, sem valor numérico
    evaluate_current(
        conn,
        criteria_path=CONFIG / "criterios_desempenho_2026-12-17.csv",
        eta_path=CONFIG / "eta" / "eta_limites_2026-12-17_v2.csv",
        actor="teste",
    )
    rows = conn.execute(
        "SELECT r.round_label, r.sample_label, r.value_numeric, r.target_numeric, "
        "r.n_participants, d.bias_pct, d.sdi, s.code, r.analyte_code, r.unit, d.outcome, "
        "d.comparison_group, d.eta_pct, d.sdi_limit "
        "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
        "JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current"
    ).fetchall()
    assert {(r[0], r[1]): tuple(r[2:7]) for r in rows} == {
        k: (Decimal(v), Decimal(t), n, Decimal(b), Decimal(z))
        for k, (v, t, n, b, z) in EXPECTED.items()
    }
    assert {tuple(r[7:]) for r in rows} == {
        ("L18", 686, "IU/l", "aceitavel", "peer", Decimal("30.0"), Decimal("3.0"))
    }
    stored = conn.execute(
        "SELECT count(*) FROM raw_result WHERE metrics_literal->'qualitative'->>'result' "
        "IN ('Negative', 'Positive')"
    ).fetchone()
    assert stored == (8,)


def test_qualitativos() -> None:
    seen = {}
    for p in _pdfs():
        rep = parse_pdf(p)
        for q in rep.pages[0].qualitative:
            assert q.method_literal == "Roche cobas/ Elecsys Anti-TSHR"
            own = q.result_literal or ""
            seen[(rep.current_round_label, q.sample_label)] = (
                own,
                q.accepted,
                q.peer_counts[own],
                q.peer_counts["Total"],
                q.all_counts[own],
                q.all_counts["Total"],
            )
    assert seen == QUALITATIVE


def test_historico_coerente_entre_relatorios() -> None:
    """A mesma ronda impressa em relatórios diferentes tem de trazer os mesmos valores."""
    seen: dict[tuple[str, str], tuple[str | None, ...]] = {}
    for p in _pdfs():
        for h in parse_pdf(p).pages[0].history:
            row = (h.target_literal, h.result_literal, h.diff_pct_literal, h.z_literal)
            assert seen.setdefault((h.round_label, h.sample_label), row) == row
    assert set(EXPECTED) <= set(seen)
