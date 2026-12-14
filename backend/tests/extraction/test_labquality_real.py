"""Testes 'golden' do parser Labquality contra PDFs reais autorizados.

Os PDFs NÃO estão no repositório (dados institucionais). Os testes correm só quando
AEQ_REAL_PDF_DIR aponta para a pasta que os contém; caso contrário são saltados.
Os valores esperados foram lidos directamente do PDF (página indicada).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from aeq.domain.metrics import MetricId, ReconciliationStatus, reconcile
from aeq.domain.values import parse_reported_value as pv
from aeq.extraction.labquality import parse_pdf

PDF_DIR = os.environ.get("AEQ_REAL_PDF_DIR")
pytestmark = pytest.mark.skipif(not PDF_DIR, reason="AEQ_REAL_PDF_DIR não definido")


def _find(fragment: str) -> Path:
    assert PDF_DIR is not None
    matches = sorted(Path(PDF_DIR).glob(f"*{fragment}*.pdf"))
    if not matches:
        pytest.skip(f"PDF {fragment!r} não disponível")
    return matches[0]


def test_lipidos_25_1_colesterol_pagina_2() -> None:
    rep = parse_pdf(_find("L_pidos_e_Lipoprote_nas_01_2025"))
    assert rep.current_round_label == "25/1"
    page = next(p for p in rep.pages if p.analyte_literal == "S-Chol")
    assert page.page == 2 and page.instrument_literal == "c702"
    s001 = next(h for h in page.history if h.is_current_round and h.sample_label == "S001")
    assert (s001.target_literal, s001.result_literal, s001.diff_pct_literal, s001.z_literal) == (
        "3.52",
        "3.43",
        "-2.60%",
        "-1.19",
    )
    block = next(b for b in page.blocks if b.sample_label == "S001")
    assert block.mapping == "valor_alvo"
    assert (
        block.peer is not None and block.peer.sd_literal == "0.08" and block.peer.n_literal == "20"
    )
    assert block.peer.unit_literal == "mmol/l"


def test_hdl_com_cabecalho_na_mesma_linha_da_unidade() -> None:
    rep = parse_pdf(_find("L_pidos_e_Lipoprote_nas_01_2025"))
    page = next(p for p in rep.pages if p.analyte_literal == "S-Chol-HDL")
    current = {h.sample_label: h for h in page.history if h.is_current_round}
    assert current["S001"].z_literal == "-2.47"  # sinal negativo preservado
    assert current["S002"].z_literal == "-2.38"


def test_apo_a2_sem_alvo_nao_inventa_valores() -> None:
    rep = parse_pdf(_find("L_pidos_e_Lipoprote_nas_01_2025"))
    page = rep.pages[0]
    assert page.analyte_literal == "S-LipoA2"
    for h in (h for h in page.history if h.is_current_round):
        assert h.target_literal == "-" and h.diff_pct_literal == "-"
        assert not pv(h.target_literal).is_exact_number  # ausente, nunca zero
    assert all(b.mapping == "ordem" for b in page.blocks)
    assert page.warnings  # a associação por ordem é sinalizada para revisão


def test_hcg_total_e_livre_em_paginas_distintas() -> None:
    rep = parse_pdf(_find("Marcadores_Tumorais_02_2025"))
    names = [p.analyte_literal for p in rep.pages]
    assert "hCG total" in names and "hCG free ß subunit" in names
    assert names.index("hCG total") != names.index("hCG free ß subunit")


def test_todos_os_diff_publicados_sao_coerentes() -> None:
    assert PDF_DIR is not None
    checked = 0
    for pdf in sorted(Path(PDF_DIR).glob("*.pdf")):
        for page in parse_pdf(pdf).pages:
            for h in page.history:
                d = (h.diff_pct_literal or "").replace("%", "")
                if d in ("", "-") or h.target_literal in (None, "-"):
                    continue
                r = reconcile(
                    MetricId.PERCENT_DIFFERENCE,
                    pv(d),
                    x=pv(h.result_literal),
                    X=pv(h.target_literal),
                )
                # alvo 0,0 torna D% não verificável — aceitável; incoerente nunca
                assert r.status is not ReconciliationStatus.INCONSISTENT, (pdf.name, page.page, h)
                checked += r.status is ReconciliationStatus.CONSISTENT
    assert checked > 100


def test_linhas_duplicadas_da_mesma_amostra_sao_sinalizadas() -> None:
    rep = parse_pdf(_find("Marcadores_Tumorais_01_2025"))
    amh = next(p for p in rep.pages if p.analyte_literal.startswith("Anti-M"))
    s004 = [h for h in amh.history if h.is_current_round and h.sample_label == "S004"]
    assert len(s004) == 2  # nenhuma linha descartada
    assert any("mais de uma linha" in w for w in amh.warnings)
