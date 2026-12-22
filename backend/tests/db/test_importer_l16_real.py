"""Importação e avaliação do L16 (PSA, LQ 2226) reais, rondas 25/1–25/4 e 26/1–26/4.

Requer AEQ_REAL_PDF_DIR_L16 (PDFs fora do Git); sem a variável o teste é saltado.
No PSA livre o peer group tem n de 5 a 11: com n < 10 a decisão é frente a «todos os métodos».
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

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L16")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L16 não definido")
CONFIG = Path(__file__).resolve().parents[3] / "config"

# (Edeia, ronda, amostra) → resultado, alvo e n do peer, média e SD de «todos», z publicado;
# transcritos dos PDFs
EXPECTED: dict[tuple[int, str, str], tuple[str, str, int, str, str, str]] = {
    (302, "25/1", "S001"): ("48.10", "46.21", 17, "43.76", "5.36", "0.90"),
    (302, "25/1", "S002"): ("4.55", "4.32", 17, "4.14", "0.40", "0.99"),
    (302, "25/2", "S001"): ("5.77", "5.57", 27, "5.61", "0.52", "0.73"),
    (302, "25/2", "S002"): ("29.50", "28.49", 27, "28.52", "2.59", "0.69"),
    (302, "25/3", "S001"): ("6.01", "5.75", 16, "5.72", "0.62", "0.65"),
    (302, "25/3", "S002"): ("13.00", "12.37", 16, "12.25", "1.17", "0.73"),
    (302, "25/4", "S001"): ("18.30", "17.91", 28, "17.60", "1.53", "0.42"),
    (302, "25/4", "S002"): ("1.17", "1.17", 28, "1.16", "0.08", "0.08"),
    (302, "26/1", "S001"): ("1.37", "1.29", 13, "1.26", "0.09", "1.15"),
    (302, "26/1", "S002"): ("9.44", "8.86", 13, "8.71", "0.63", "1.17"),
    (302, "26/2", "S001"): ("11.10", "11.41", 23, "11.32", "1.20", "-0.49"),
    (302, "26/2", "S002"): ("2.72", "2.79", 23, "2.80", "0.26", "-0.47"),
    (302, "26/3", "S001"): ("26.40", "25.37", 15, "25.31", "2.44", "0.77"),
    (302, "26/3", "S002"): ("2.71", "2.59", 15, "2.59", "0.25", "1.12"),
    (302, "26/4", "S001"): ("4.64", "4.75", 31, "4.67", "0.30", "-0.78"),
    (302, "26/4", "S002"): ("8.73", "8.83", 31, "8.70", "0.63", "-0.33"),
    (2302, "25/1", "S001"): ("2.890", "3.299", 7, "3.435", "0.430", "-1.19"),
    (2302, "25/1", "S002"): ("0.433", "0.537", 7, "0.567", "0.112", "-1.20"),
    (2302, "25/2", "S001"): ("0.413", "0.557", 10, "0.635", "0.143", "-1.33"),
    (2302, "25/2", "S002"): ("1.890", "2.615", 10, "2.995", "0.746", "-1.29"),
    (2302, "25/3", "S001"): ("0.391", "0.345", 5, "0.382", "0.052", "1.53"),
    (2302, "25/3", "S002"): ("0.765", "0.656", 5, "0.718", "0.102", "1.58"),
    (2302, "25/4", "S001"): ("1.380", "1.353", 9, "1.364", "0.110", "0.30"),
    (2302, "25/4", "S002"): ("0.151", "0.145", 9, "0.143", "0.013", "0.62"),
    (2302, "26/1", "S001"): ("0.189", "0.189", 5, "0.186", "0.019", "-0.03"),
    (2302, "26/1", "S002"): ("1.090", "1.067", 5, "1.119", "0.193", "0.23"),
    (2302, "26/2", "S001"): ("0.878", "1.099", 9, "1.209", "0.254", "-1.09"),
    (2302, "26/2", "S002"): ("0.255", "0.312", 9, "0.340", "0.054", "-1.52"),
    (2302, "26/3", "S001"): ("2.630", "2.076", 5, "2.246", "0.590", "1.42"),
    (2302, "26/3", "S002"): ("0.331", "0.265", 5, "0.282", "0.051", "1.57"),
    (2302, "26/4", "S001"): ("0.557", "0.548", 11, "0.593", "0.073", "0.18"),
    (2302, "26/4", "S002"): ("0.988", "1.001", 11, "1.079", "0.146", "-0.11"),
}
ETA = {302: Decimal("19.9"), 2302: Decimal("25.0")}


def _pdfs() -> list[Path]:
    return sorted(Path(PDF_DIR or ".").glob("*.pdf"))


def test_l16_2025_2026(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    for p in _pdfs():
        out = import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
        assert (out.status, out.projected, out.warnings) == ("importado", 4, [])
    evaluate_current(
        conn,
        criteria_path=CONFIG / "criterios_desempenho_2026-12-17.csv",
        eta_path=CONFIG / "eta" / "eta_limites_2026-12-17_v2.csv",
        actor="teste",
    )
    rows = conn.execute(
        "SELECT s.code, r.analyte_code, r.round_label, r.sample_label, r.value_numeric, "
        "r.target_numeric, r.n_participants, r.unit, d.outcome, d.comparison_group, d.eta_pct, "
        "d.sdi_limit, d.bias_pct, d.sdi "
        "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
        "JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current"
    ).fetchall()
    assert {(r[1], r[2], r[3]): (r[4], r[5], r[6]) for r in rows} == {
        k: (Decimal(v), Decimal(t), n) for k, (v, t, n, _, _, _) in EXPECTED.items()
    }
    assert {(r[0], r[7], r[8], r[11]) for r in rows} == {
        ("L16", "µg/L", "aceitavel", Decimal("3.0"))
    }
    for r in rows:
        value, target, n, mean, sd, z = EXPECTED[(r[1], r[2], r[3])]
        assert r[10] == ETA[r[1]]
        if n >= 10:
            assert r[9] == "peer"
            assert float(r[13]) == float(z)
            # tolerância: o alvo impresso está arredondado (1,17 tem ±0,43 %)
            bias = (Decimal(value) / Decimal(target) - 1) * 100
            assert float(r[12]) == pytest.approx(float(bias), abs=0.5)
        else:
            assert r[9] == "todos"
            diff = Decimal(value) - Decimal(mean)
            assert float(r[12]) == pytest.approx(float(diff / Decimal(mean) * 100), abs=0.01)
            assert float(r[13]) == pytest.approx(float(diff / Decimal(sd)), abs=0.01)


def test_historico_coerente_entre_relatorios() -> None:
    """A mesma ronda impressa em relatórios diferentes tem de trazer os mesmos valores."""
    seen: dict[tuple[str, str, str], tuple[str | None, ...]] = {}
    for p in _pdfs():
        for page in parse_pdf(p).pages:
            for h in page.history:
                row = (h.target_literal, h.result_literal, h.diff_pct_literal, h.z_literal)
                key = (page.analyte_literal, h.round_label, h.sample_label)
                assert seen.setdefault(key, row) == row
    names = {302: "PSA (total)", 2302: "PSA free"}
    assert {(names[a], r, s) for a, r, s in EXPECTED} <= set(seen)
