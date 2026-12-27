"""Relatório por período / comprovativo por analito (pedido de 18/12/2026)."""

from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any

import pdfplumber
import psycopg
import pytest
from openpyxl import load_workbook
from test_report import _setup

from aeq.services import records
from aeq.services.period_report import _equipment, equipment_options, pct, period_report
from aeq.services.period_report_export import summary_lines, to_pdf, to_xlsx

ANO = {"date_from": date(2025, 1, 1), "date_to": date(2025, 12, 31)}


def test_primeira_pagina_conta_resultados_e_analitos(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    # L2 25/1: S001 falha, S002/S003 aceitáveis, S004 não submetida (fora do denominador).
    _setup(conn, tmp_path)
    rep = period_report(conn, **ANO, today=date(2026, 12, 18))
    s = rep["resumo"]
    assert s["area"] == "CORE" and s["responsavel"] == "José Coelho"
    assert s["resultados_avaliados"] == 3 and s["analitos_avaliados"] == 1
    assert s["falhas"] == 1 and s["analitos_com_falha"] == 1
    assert s["nao_submetidos"] == 1
    assert str(s["pct_falhas"]) == "33.3"
    assert s["falhas_por_causa"]["por_classificar"] == 1
    assert len(rep["resultados"]) == 4 and len(rep["documentos"]) == 1
    itens = dict(summary_lines(rep))
    assert itens["Período"] == "desde 01/01/2025 a 31/12/2025"
    assert itens["Percentagem total de falhas"] == "33,3 %"
    assert itens["Gerado em"] == "18/12/2026" and itens["Responsável"] == "José Coelho"


def test_causa_do_caso_reparte_falhas_e_admin_sem_resultado(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    keys = _setup(conn, tmp_path)
    cid = records.open_case(conn, author="JC", description="S001", result_key_ids=[keys["S001"]])
    records.update_case(conn, cid, actor="JC", category="analítica/metodológica")
    records.open_case(
        conn,
        author="JC",
        description="Envio esquecido",
        scheme_id=keys["scheme"],
        round_label="25/1",
        category="administrativa/processual",
    )
    s = period_report(conn, **ANO)["resumo"]
    assert s["falhas"] == 1 and s["falhas_por_causa"]["analiticas"] == 1
    assert s["falhas_administrativas_sem_resultado"] == 1
    # José, 18/12: falhas administrativas «não são imputáveis ao método» → não contam.
    records.update_case(conn, cid, actor="JC", category="administrativa/processual")
    s = period_report(conn, **ANO)["resumo"]
    assert s["falhas"] == 0 and s["falhas_nao_imputaveis"] == 1
    assert s["analitos_com_falha"] == 0 and str(s["pct_falhas"]) == "0.0"
    assert s["resultados_avaliados"] == 3  # continua avaliado, sem falha do método


def test_periodo_pela_data_de_tratamento_e_ensaios_sem_data(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _setup(conn, tmp_path, treated=False)
    s = period_report(conn, **ANO)["resumo"]
    assert s["resultados_avaliados"] == 0 and s["pct_falhas"] is None
    assert s["ensaios_sem_data_tratamento"] == ["L2 25/1"]


def test_comprovativo_por_analito_e_responsavel(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _setup(conn, tmp_path)
    code = conn.execute("SELECT DISTINCT analyte_code FROM result_key").fetchone()
    assert code is not None
    rep = period_report(conn, **ANO, analyte_codes=[int(code[0])], responsible="Outra Pessoa")
    assert rep["resumo"]["analitos_filtro"] and rep["resumo"]["responsavel"] == "Outra Pessoa"
    assert rep["resumo"]["resultados_avaliados"] == 3
    # Analito sem resultados: relatório vazio, não erro.
    vazio = period_report(conn, **ANO, analyte_codes=[999999])["resumo"]
    assert vazio["resultados_avaliados"] == 0 and vazio["analitos_avaliados"] == 0


def _pdf_text(rep: dict[str, Any]) -> str:
    with pdfplumber.open(BytesIO(to_pdf(rep, generated_by="jc"))) as doc:
        return "\n".join(p.extract_text() for p in doc.pages)


def test_falhas_com_tratamento_e_comentario_so_se_escolhido(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    keys = _setup(conn, tmp_path)
    # Falha por tratar: aparece como tal, não se esconde.
    [f] = period_report(conn, **ANO)["falhas"]
    assert f["caso_id"] is None and f["tratamento"] == []
    assert "por tratar" in _pdf_text(period_report(conn, **ANO))
    cid = records.open_case(conn, author="JC", description="S001", result_key_ids=[keys["S001"]])
    records.update_case(
        conn, cid, actor="JC", category="analítica/metodológica", root_cause="Lote de calibrador"
    )
    records.add_action(
        conn, cid, actor="JC", kind="correctiva", description="Recalibrar", owner="Pessoa X"
    )
    records.add_result_comment(
        conn, result_key_id=keys["S001"], text="Valor <baixo & a rever", author="JC"
    )
    rep = period_report(conn, **ANO)
    [f] = rep["falhas"]
    [c] = f["comentarios_disponiveis"]
    assert f["comentarios"] == [] and c["incluido"] is False
    text = _pdf_text(rep)
    assert "Lote de calibrador" in text and "Recalibrar" in text
    assert "a rever" not in text and "Pessoa X" not in text  # nada interno sem escolha
    # O Excel segue a mesma regra.
    wb = load_workbook(BytesIO(to_xlsx(rep, generated_by="jc")))
    assert "a rever" not in str(list(wb["Falhas"].values))
    text = _pdf_text(period_report(conn, **ANO, comment_ids=[c["id"]]))
    assert "Valor <baixo & a rever" in text
    assert "SHA-256" not in text


def test_filtro_por_equipamento_finalidade_e_destinatario(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _setup(conn, tmp_path)
    base = period_report(conn, **ANO)
    names = {r["equipamento"] for r in base["resultados"]}
    options = equipment_options(conn)
    assert {o["nome"] for o in options} == {n for n in names if n}
    none = period_report(conn, **ANO, equipment=["não existe"])
    assert none["resultados"] == [] and none["falhas"] == []
    # A finalidade e o destinatário identificam o documento; os números não mudam.
    rep = period_report(conn, **ANO, purpose="cliente", recipient="  Cliente   A ")
    assert rep["resumo"]["destinatario"] == "Cliente A"
    assert rep["resumo"]["falhas"] == base["resumo"]["falhas"]
    assert len(rep["falhas"]) == len(base["falhas"])
    assert "Informação a cliente" in _pdf_text(rep) and "Cliente A" in _pdf_text(rep)
    with pytest.raises(ValueError):
        period_report(conn, **ANO, purpose="outra")
    with pytest.raises(ValueError):
        period_report(conn, **ANO, recipient="x" * 121)


def test_cobas_e801_e_e801_sao_o_mesmo_equipamento() -> None:
    assert _equipment("X", "L0", None, {"instrument": "cobas e801"}, None) == "e801"
    assert _equipment("X", "L0", None, {"instrument": "e801"}, None) == "e801"
    assert _equipment("X", "L0", None, {"instrument": "e801"}, "CRL-1") == "CRL-1"
    assert _equipment("X", "L0", None, None, None) is None


def test_datas_invertidas_recusadas(conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(ValueError):
        period_report(conn, date_from=date(2025, 12, 31), date_to=date(2025, 1, 1))


def test_pdf_e_excel_com_os_mesmos_numeros(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _setup(conn, tmp_path)
    rep = period_report(conn, **ANO)
    pdf = to_pdf(rep, generated_by="t")
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000
    wb = load_workbook(BytesIO(to_xlsx(rep, generated_by="t")))
    resumo = {
        r[0]: r[1] for r in wb["Resumo"].iter_rows(min_row=4, max_col=2, values_only=True) if r[0]
    }
    assert resumo["N.º total de resultados avaliados"] == "3"
    assert resumo["Percentagem total de falhas"] == "33,3 %"
    assert (
        wb["Resultados"].max_row == 5
        and wb["Documentos"].max_row == 2
        and wb["Falhas"].max_row == 2
    )


def test_pct_arredonda_meio_para_cima() -> None:
    assert str(pct(1, 8)) == "12.5" and str(pct(1, 3)) == "33.3" and pct(1, 0) is None
