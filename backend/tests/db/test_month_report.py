"""Relatório mensal de AEQ (desenho aprovado por José Coelho a 20/12/2026)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

import pdfplumber
import psycopg
import pytest
from openpyxl import load_workbook
from test_report import _setup

from aeq.services import month_report_export, records, sample_info
from aeq.services.month_report import _inter_instrument, month_bounds, month_report

MARCO = {"year": 2025, "month": 3}  # _setup trata L2 25/1 a 10/03/2025


def test_rosto_conta_como_o_relatorio_por_periodo(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _setup(conn, tmp_path)
    rep = month_report(conn, **MARCO, today=date(2026, 12, 20))
    s = rep["resumo"]
    assert rep["mes_nome"] == "março de 2025" and rep["validado_por"] == "José Coelho"
    assert s["ensaios_tratados"] == 1 and s["resultados_avaliados"] == 3
    assert s["falhas"] == 1 and str(s["pct_falhas"]) == "33.3"
    [e] = rep["ensaios"]
    assert (e["programa"], e["ronda"], e["avaliados"], e["falhas"]) == ("L2", "25/1", 3, 1)
    assert e["fora_outros"] == 1  # S004 não submetida
    assert e["criterios"] and e["tabelas_eta"] and len(e["documentos"]) == 1
    # Peer e todos lado a lado (como em 2023).
    r0 = e["resultados"][0]
    assert {"peer", "todos", "caracteristicas", "comentarios"} <= r0.keys()
    # Falha sem caso: gera, com aviso (decisão de 20/12/2026).
    [f] = rep["falhas"]
    assert f["estado_caso"] == "sem caso" and f["causa"] == "por classificar"
    assert rep["falhas_sem_caso"] == 1
    assert any("sem caso registado" in w for w in rep["avisos"])
    # Fora do mês: vazio, sem erro.
    vazio = month_report(conn, year=2025, month=4)
    assert vazio["ensaios"] == [] and vazio["resumo"]["resultados_avaliados"] == 0


def test_falha_mostra_causa_accao_e_comentario(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    keys = _setup(conn, tmp_path)
    cid = records.open_case(conn, author="JC", description="S001", result_key_ids=[keys["S001"]])
    records.update_case(
        conn, cid, actor="JC", category="analítica/metodológica", root_cause="Lote de calibrador"
    )
    records.add_action(
        conn, cid, actor="JC", kind="correctiva", description="Recalibrar", owner="JC"
    )
    records.add_result_comment(
        conn, result_key_id=keys["S001"], text="Amostra reprocessada 2 vezes", author="JC"
    )
    rep = month_report(conn, **MARCO)
    [f] = rep["falhas"]
    assert f["caso_id"] == cid and f["causa"] == "analítica/metodológica"
    assert "Lote de calibrador" in f["justificacao_accao"]
    assert "Acção correctiva: Recalibrar (por concluir)" in f["justificacao_accao"]
    assert f["comentarios"] == ["Amostra reprocessada 2 vezes"]
    assert "Amostra reprocessada" in month_report_export.failure_text(f)
    assert rep["falhas_sem_caso"] == 0
    assert not any("sem caso registado" in w for w in rep["avisos"])


def test_pendentes_de_meses_anteriores(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    keys = _setup(conn, tmp_path)
    abril = month_report(conn, year=2025, month=4)
    pa = abril["pendentes_anteriores"]
    assert [r["amostra"] for r in pa["falhas_sem_caso"]] == ["S001"]
    assert pa["casos_abertos"] == []
    cid = records.open_case(conn, author="JC", description="S001", result_key_ids=[keys["S001"]])
    pa = month_report(conn, year=2025, month=4)["pendentes_anteriores"]
    assert pa["falhas_sem_caso"] == []
    [c] = pa["casos_abertos"]
    assert c["caso_id"] == cid and c["programas"] == ["L2 25/1"] and c["resultados"] == 1


def test_caracteristicas_da_amostra(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _setup(conn, tmp_path)
    sid = sample_info.record(
        conn,
        scheme_code="L2",
        round_label="25/1",
        sample_label="S001",
        description="  Pooled normal   human serum ",
        source="manual",
        author="JC",
    )
    assert sid is not None
    # O mesmo texto (espaços normalizados) não cria nova linha.
    again = sample_info.record(
        conn,
        scheme_code="L2",
        round_label="25/1",
        sample_label="S001",
        description="Pooled normal human serum",
        source="manual",
        author="JC",
    )
    assert again is None
    cur = sample_info.current(conn, "L2", "25/1")
    assert cur["S001"]["caracteristicas"] == "Pooled normal human serum"
    rep = month_report(conn, **MARCO)
    amostras = {a["amostra"]: a["caracteristicas"] for a in rep["ensaios"][0]["amostras"]}
    assert amostras["S001"] == "Pooled normal human serum" and amostras["S002"] is None
    with pytest.raises(records.RecordError):
        sample_info.record(
            conn,
            scheme_code="XX",
            round_label="25/1",
            sample_label="S001",
            description="abc",
            source="manual",
            author="JC",
        )
    with pytest.raises(records.RecordError):
        sample_info.record(
            conn,
            scheme_code="L2",
            round_label="25/1",
            sample_label="S001",
            description="abc",
            source="inventada",
            author="JC",
        )


def test_caracteristicas_csv_simula_e_aplica(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _setup(conn, tmp_path)
    good = tmp_path / "amostras.csv"
    good.write_text(
        "programa;ronda;amostra;caracteristicas\n"
        "L2;25/1;S001;Lyophilised human serum\n"
        "L2;25/9;S001;Ronda ainda não importada\n",
        encoding="utf-8",
    )
    plan = sample_info.load_csv(conn, good, author="JC")
    assert len(plan.novas) == 2 and not plan.aplicado
    assert plan.sem_resultados == [("L2", "25/9", "S001")]
    assert sample_info.current(conn, "L2", "25/1") == {}  # simulação não grava
    plan = sample_info.load_csv(conn, good, author="JC", apply=True)
    assert plan.aplicado
    assert sample_info.current(conn, "L2", "25/1")["S001"]["origem"] == "csv"
    assert sample_info.load_csv(conn, good, author="JC").iguais == 2
    bad = tmp_path / "mau.csv"
    bad.write_text("programa;ronda;amostra;caracteristicas\nZZ;25/1;S001;texto\n", "utf-8")
    plan = sample_info.load_csv(conn, bad, author="JC", apply=True)
    assert plan.erros and not plan.aplicado


def test_pdf_e_excel(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _setup(conn, tmp_path)
    rep = month_report(conn, **MARCO, today=date(2026, 12, 27))
    pdf = month_report_export.to_pdf(rep, generated_by="t")
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000
    with pdfplumber.open(BytesIO(pdf)) as doc:
        capa, detalhe = doc.pages[0].extract_text(), doc.pages[1].extract_text()
        fontes = {c["fontname"] for c in doc.pages[0].chars}
    # Elaborado/validado no cabeçalho da 1.ª página, antes das tabelas (pedido de 27/12/2026).
    assert "Gerado em 27/12/2026 por t" in capa and "Validado por José Coelho" in capa
    assert capa.index("Validado por") < capa.index("Ensaios tratados no mês")
    assert "ronda 25/1" in detalhe.splitlines()[0]
    assert all("SourceSans3" in f for f in fontes)  # letra incorporada no PDF
    wb = load_workbook(BytesIO(month_report_export.to_xlsx(rep, generated_by="t")))
    rosto = {r[0]: r[1] for r in wb["Rosto"].iter_rows(min_row=3, max_col=2, values_only=True)}
    assert rosto["Resultados avaliados"] == "3" and rosto["% falhas"] == "33,3 %"
    assert wb["Resultados"].max_row == 5 and wb["Falhas"].max_row == 2
    assert wb["Ensaios"].max_row == 2


def test_mes_invalido() -> None:
    with pytest.raises(ValueError):
        month_bounds(2025, 13)
    assert month_bounds(2024, 2) == (date(2024, 2, 1), date(2024, 2, 29))


def _row(inst: str, value: str, eta: str | None = "7.7", sample: str = "S001") -> dict[str, Any]:
    return {
        "analito": "Leucócitos",
        "codigo_edeia": 368,
        "amostra": sample,
        "unidade": "x10^9/l",
        "equipamento": inst,
        "resultado": Decimal(value),
        "operador": "=",
        "eta_pct": None if eta is None else Decimal(eta),
        "contagem": "avaliado",
    }


def test_comparacao_entre_equipamentos_dois_tercos_do_eta() -> None:
    # 10,0 / 10,4 → amplitude 3,92 % < 2/3 × 7,7 = 5,13 % → cumpre.
    [c] = _inter_instrument([_row("CRL-511", "10.0"), _row("CRL-512", "10.4")])
    assert round(c["amplitude_pct"], 2) == Decimal("3.92") and c["cumpre"] is True
    # 10,0 / 10,6 → 5,83 % ≥ 5,13 % → não cumpre.
    [c] = _inter_instrument([_row("CRL-511", "10.0"), _row("CRL-512", "10.6")])
    assert c["cumpre"] is False
    # Sem ETa → sem veredicto; um só equipamento → não aparece.
    [c] = _inter_instrument([_row("A", "1", None), _row("B", "2", None)])
    assert c["cumpre"] is None
    assert _inter_instrument([_row("A", "1")]) == []


def test_nome_curto_para_impressao(conn: psycopg.Connection[Any]) -> None:
    from aeq.services.month_report import short_names

    conn.execute(
        "INSERT INTO analyte (code, name) VALUES "
        "(102503, 'RDW-CV (componente do hemograma 503; confirmado pela tabela de ETa)'), "
        "(20, 'Proteína C Reactiva; no L13 o reagente é hs (CRPHS)') ON CONFLICT DO NOTHING"
    )
    names = short_names(conn)
    assert names[102503] == "RDW-CV"
    assert names[20] == "Proteína C Reactiva"


def test_normalizar_unidade_em_falta(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    from aeq.services.unit_fix import normalize_missing_unit

    keys = _setup(conn, tmp_path)
    code_row = conn.execute("SELECT DISTINCT analyte_code FROM result_key").fetchone()
    assert code_row is not None
    code = int(code_row[0])
    # Simula a importação antiga sem unidade na S002 (nova versão sem unidade).
    conn.execute(
        "UPDATE result_version SET is_current = false WHERE result_key_id = %s AND is_current",
        (keys["S002"],),
    )
    conn.execute(
        "INSERT INTO result_version (result_key_id, version_no, raw_result_id, status, "
        "value_kind, operator, value_numeric, value_decimals, created_by) "
        "SELECT result_key_id, version_no + 1, raw_result_id, status, value_kind, operator, "
        "value_numeric, value_decimals, 't' FROM result_version WHERE result_key_id = %s "
        "ORDER BY version_no DESC LIMIT 1",
        (keys["S002"],),
    )
    fixed = normalize_missing_unit(
        conn,
        scheme_code="L2",
        analyte_code=code,
        unit="mmol/l",
        reason="Unidade «x109E/l» não lida",
        actor="JC",
    )
    assert fixed == [keys["S002"]]
    unit, kind = conn.execute(
        "SELECT r.unit, ce.kind FROM v_result_current r "
        "JOIN correction_event ce ON ce.to_version_id = r.result_version_id "
        "WHERE r.result_key_id = %s",
        (keys["S002"],),
    ).fetchone() or (None, None)
    assert unit == "mmol/l" and kind == "normalizacao"
    # Segunda vez: nada a corrigir.
    assert (
        normalize_missing_unit(
            conn, scheme_code="L2", analyte_code=code, unit="mmol/l", reason="repetição", actor="JC"
        )
        == []
    )
    with pytest.raises(records.RecordError):
        normalize_missing_unit(
            conn, scheme_code="L2", analyte_code=code, unit="", reason="motivo", actor="JC"
        )
