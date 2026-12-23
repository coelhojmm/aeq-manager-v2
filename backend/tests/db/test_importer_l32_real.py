"""Importação e avaliação do L32 (leucograma, LQ 4233) reais, rondas 25/1–25/4 e 26/1–26/3.

Requer AEQ_REAL_PDF_DIR_L32 (PDFs fora do Git); sem a variável o teste é saltado.
Uma amostra por ronda, medida em três analisadores XR (na 25/2 foram outros três dos cinco).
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

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L32")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L32 não definido")
CONFIG = Path(__file__).resolve().parents[3] / "config"

SERIAL = {
    "CRL-511": "13034",
    "CRL-512": "13036",
    "CRL-513": "13038",
    "CRL-514": "13039",
    "CRL-515": "11458",
}
USUAL = ("CRL-511", "CRL-512", "CRL-513")
INSTRUMENTS = {"25/2": ("CRL-513", "CRL-514", "CRL-515")}

# (ronda, Edeia) → alvo e n do peer, resultados pela ordem dos equipamentos da ronda; obtidos dos
# PDFs com pdftotext, independente do extractor
EXPECTED: dict[tuple[str, int], tuple[str, int, str]] = {
    ("25/1", 368): ("8.0", 18, "8.1 8.1 8.3"),
    ("25/1", 103369): ("2.34", 18, "2.39 2.33 2.31"),
    ("25/1", 104369): ("0.16", 18, "0.16 0.13 0.23"),
    ("25/1", 100369): ("4.10", 18, "4.09 4.16 4.20"),
    ("25/1", 101369): ("1.06", 18, "1.04 1.05 1.12"),
    ("25/1", 102369): ("0.388", 18, "0.400 0.390 0.410"),
    ("25/2", 368): ("4.2", 22, "4.3 4.2 4.1"),
    ("25/2", 103369): ("0.63", 22, "0.73 0.60 0.62"),
    ("25/2", 104369): ("0.05", 22, "0.04 0.06 0.05"),
    ("25/2", 100369): ("2.61", 22, "2.62 2.68 2.57"),
    ("25/2", 101369): ("0.66", 22, "0.69 0.67 0.65"),
    ("25/2", 102369): ("0.196", 22, "0.200 0.210 0.200"),
    ("25/3", 368): ("21.3", 24, "21.2 21.3 21.3"),
    ("25/3", 103369): ("4.51", 24, "4.72 4.61 4.75"),
    ("25/3", 104369): ("0.40", 24, "0.35 0.44 0.38"),
    ("25/3", 100369): ("12.21", 24, "11.94 12.03 11.90"),
    ("25/3", 101369): ("3.09", 24, "3.14 3.20 3.21"),
    ("25/3", 102369): ("1.031", 24, "1.050 1.030 1.050"),
    ("25/4", 368): ("4.0", 23, "4.0 4.0 4.1"),
    ("25/4", 103369): ("0.53", 23, "0.57 0.48 0.57"),
    ("25/4", 104369): ("0.07", 23, "0.08 0.06 0.08"),
    ("25/4", 100369): ("2.57", 23, "2.53 2.60 2.55"),
    ("25/4", 101369): ("0.64", 23, "0.61 0.67 0.68"),
    ("25/4", 102369): ("0.191", 22, "0.190 0.190 0.190"),
    ("26/1", 368): ("21.3", 45, "18.4 18.5 18.5"),
    ("26/1", 103369): ("4.40", 45, "4.74 4.63 4.73"),
    ("26/1", 104369): ("0.33", 45, "0.26 0.28 0.22"),
    ("26/1", 100369): ("11.81", 45, "12.34 12.44 12.55"),
    ("26/1", 101369): ("3.03", 45, "3.09 3.06 3.11"),
    ("26/1", 102369): ("0.878", 45, "1.020 1.050 1.060"),
    ("26/2", 368): ("4.0", 31, "4.0 4.0 4.0"),
    ("26/2", 103369): ("0.53", 31, "0.52 0.56 0.56"),
    ("26/2", 104369): ("0.15", 31, "0.12 0.14 0.19"),
    ("26/2", 100369): ("2.19", 31, "2.53 2.48 2.44"),
    ("26/2", 101369): ("0.66", 31, "0.67 0.65 0.65"),
    ("26/2", 102369): ("0.196", 31, "0.190 0.200 0.200"),
    ("26/3", 368): ("7.7", 43, "7.5 7.8 7.6"),
    ("26/3", 103369): ("2.28", 43, "2.19 2.32 2.28"),
    ("26/3", 104369): ("0.13", 43, "0.11 0.13 0.14"),
    ("26/3", 100369): ("3.91", 43, "3.86 3.89 3.90"),
    ("26/3", 101369): ("1.01", 43, "0.96 1.06 0.95"),
    ("26/3", 102369): ("0.373", 43, "0.370 0.390 0.360"),
}
ETA = {368: "7.7", 100369: "14.6", 101369: "66.4", 102369: "24.0", 103369: "26.4", 104369: "50.9"}


def _pdfs() -> list[Path]:
    return sorted(Path(PDF_DIR or ".").glob("*.pdf"))


def test_l32_2025_2026(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    for number, serial in SERIAL.items():
        conn.execute(
            "INSERT INTO instrument (internal_number, model, serial_number, serial_key) "
            "VALUES (%s, 'XR', %s, %s)",
            (number, serial, serial),
        )
    for p in _pdfs():
        out = import_labquality_pdf(conn, p, storage_dir=tmp_path, actor="teste")
        assert (out.status, out.projected, out.warnings) == ("importado", 18, [])
    evaluate_current(
        conn,
        criteria_path=CONFIG / "criterios_desempenho_2026-12-17.csv",
        eta_path=CONFIG / "eta" / "eta_limites_2026-12-17_v2.csv",
        actor="teste",
    )
    rows = conn.execute(
        "SELECT r.round_label, r.analyte_code, i.internal_number, r.value_numeric, "
        "r.target_numeric, r.n_participants, r.unit, s.code, r.sample_label, d.outcome, "
        "d.comparison_group, d.eta_pct, d.sdi_limit "
        "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
        "JOIN instrument i ON i.id = r.instrument_id "
        "JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current"
    ).fetchall()
    assert {(r[0], r[1], r[2]): (r[3], r[4], r[5]) for r in rows} == {
        (rnd, code, number): (Decimal(value), Decimal(target), n)
        for (rnd, code), (target, n, values) in EXPECTED.items()
        for number, value in zip(INSTRUMENTS.get(rnd, USUAL), values.split(), strict=True)
    }
    assert len(rows) == 126
    assert {(r[6], r[7], r[8], r[10], r[12]) for r in rows} == {
        ("10^9/l", "L32", "S004", "peer", Decimal("3.0"))
    }
    assert {r[1]: str(r[11]) for r in rows} == ETA
    # Únicas falhas: leucócitos da 26/1, nos três analisadores (−13,2 a −13,7 %, z ≈ −8).
    assert {(r[0], r[1], r[2]) for r in rows if r[9] != "aceitavel"} == {
        ("26/1", 368, number) for number in USUAL
    }
    assert {r[9] for r in rows} == {"aceitavel", "falha"}


def test_historico_coerente_entre_relatorios() -> None:
    """A mesma ronda impressa em relatórios diferentes tem de trazer os mesmos valores."""
    seen: dict[tuple[str, str | None, str], tuple[str | None, ...]] = {}
    for p in _pdfs():
        for page in parse_pdf(p).pages:
            for h in page.history:
                row = (h.target_literal, h.result_literal, h.diff_pct_literal, h.z_literal)
                key = (page.analyte_literal, page.instrument_literal, h.round_label)
                assert seen.setdefault(key, row) == row
    assert len(seen) == 132  # 126 + a 24/4, que só aparece no XR1 (6 parâmetros)
