"""L13 (Myocardial markers) 2025: PDFs reais (saltado sem AEQ_REAL_PDF_DIR_L13; fora do Git).

Desde a ronda 25/2 a coluna Sample vem em duas linhas ("Specimen" / "S002") e, em 25/4 e 25/5,
o histórico continua numa página sem linha de analito. Valores conferidos com o PDF.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from aeq.extraction.labquality import parse_pdf

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR_L13")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR_L13 não definido")


def _reports() -> dict[str, object]:
    out = {}
    for p in Path(PDF_DIR or ".").glob("*.pdf"):
        r = parse_pdf(p)
        out[r.current_round_label] = r
    return out


def test_cinco_rondas_nove_amostras_cada() -> None:
    reports = _reports()
    assert sorted(reports) == ["25/1", "25/2", "25/3", "25/4", "25/5"]
    for r in reports.values():
        cur = [h for p in r.pages for h in p.history if h.is_current_round]  # type: ignore[attr-defined]
        assert len(cur) == 9  # CK-MB, mioglobina, TnI, TnT × 2 amostras + PCR × 1


def test_amostra_em_duas_linhas() -> None:
    r = _reports()["25/2"]
    tnt = next(p for p in r.pages if p.analyte_literal == "Troponin T")  # type: ignore[attr-defined]
    s001 = next(h for h in tnt.history if h.is_current_round and h.sample_label == "S001")
    assert (s001.target_literal, s001.result_literal, s001.z_literal) == ("112.8", "155.0", "3.47")


def test_pagina_de_continuacao_assinalada() -> None:
    r = _reports()["25/4"]
    assert any("continuação do histórico" in w for w in r.warnings)  # type: ignore[attr-defined]
