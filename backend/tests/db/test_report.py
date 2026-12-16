"""Fatia F: relatório mensal (denominador, exclusões, causas, período da ronda, Excel)."""

from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any

import psycopg
import pytest
from lq_synth import make_file as _file
from lq_synth import page as _page
from lq_synth import report as _report
from openpyxl import load_workbook

from aeq.services import records
from aeq.services.evaluator import evaluate_current
from aeq.services.importer import import_labquality_pdf
from aeq.services.report import (
    monthly_report,
    report_xlsx,
    set_treatment_date,
    treatment_dates,
)

CONFIG = Path(__file__).resolve().parents[3] / "config"
CRIT = CONFIG / "criterios_desempenho_2026-12-15.csv"
ETA = CONFIG / "eta" / "eta_limites_2026-12-15.csv"


def _setup(conn: psycopg.Connection[Any], tmp_path: Path, treated: bool = True) -> dict[str, int]:
    """L2 25/1, tratado a 10/03/2025.

    S001 falha, S002 e S003 aceitáveis, S004 não submetida.
    """
    page = _page(
        "S-Chol",
        [
            ("S001", "5.00", "6.00"),
            ("S002", "4.00", "4.10"),
            ("S003", "3.00", "3.05"),
            ("S004", "2.00", ""),
        ],
    )
    page.history[0] = page.history[0].model_copy(
        update={"diff_pct_literal": "20.0%", "z_literal": "4.00"}
    )
    page.history[3] = page.history[3].model_copy(update={"diff_pct_literal": "", "z_literal": ""})
    rep = _report([page])
    rep.month_literal = "February"
    import_labquality_pdf(
        conn,
        _file(tmp_path, "a.pdf", b"a"),
        storage_dir=tmp_path,
        actor="t",
        report=rep,
    )
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    keys = dict(conn.execute("SELECT sample_label, result_key_id FROM v_result_current").fetchall())
    scheme = conn.execute("SELECT id FROM scheme WHERE code='L2'").fetchone()
    assert scheme is not None
    keys["scheme"] = int(scheme[0])
    if treated:
        set_treatment_date(
            conn,
            scheme_id=keys["scheme"],
            round_label="25/1",
            treated_on=date(2025, 3, 10),
            actor="JC",
        )
    return keys


def test_mes_da_data_de_tratamento_e_denominador(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _setup(conn, tmp_path)
    [row] = monthly_report(conn, year=2025)
    assert row.scheme_code == "L2" and row.rounds == ["25/1"]
    assert row.total == 4 and row.nao_submetidas == 1
    assert row.denominador == 3 and row.conformes == 2
    assert row.fora_criterio_por_classificar == 1 and row.falha_metodo == 0
    assert str(row.pct_conformes) == "66.7" and str(row.pct_sem_falha_metodo) == "100.0"


def test_causa_do_caso_decide_falha_do_metodo(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    keys = _setup(conn, tmp_path)
    cid = records.open_case(
        conn, author="JC", description="S001 fora do critério", result_key_ids=[keys["S001"]]
    )
    records.update_case(
        conn,
        cid,
        actor="JC",
        category="administrativa/processual",
        root_cause="Erro de transcrição",
    )
    [row] = monthly_report(conn)
    assert row.fora_criterio_administrativa == 1 and row.falha_metodo == 0
    records.update_case(conn, cid, actor="JC", category="analítica/metodológica")
    [row] = monthly_report(conn)
    assert row.falha_metodo == 1 and str(row.pct_sem_falha_metodo) == "66.7"


def test_exclusoes_e_falha_administrativa_sem_resultado(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    keys = _setup(conn, tmp_path)
    code = conn.execute("SELECT analyte_code FROM result_key LIMIT 1").fetchone()
    assert code is not None
    records.record_round_event(
        conn,
        scheme_id=keys["scheme"],
        round_label="25/1",
        kind="transporte",
        effect="excluir_analitos",
        analyte_codes=[code[0]],
        text="Amostras descongeladas",
        author="JC",
    )
    records.open_case(
        conn,
        author="JC",
        description="Ronda seguinte não enviada",
        scheme_id=keys["scheme"],
        round_label="25/1",
        category="administrativa/processual",
    )
    [row] = monthly_report(conn)
    assert row.excluidas_ocorrencia == 3 and row.nao_submetidas == 1
    assert row.denominador == 0 and row.pct_conformes is None
    assert row.falhas_administrativas_sem_resultado == 1


def test_politica_nao_avaliaveis(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _setup(conn, tmp_path)
    vid = conn.execute(
        "SELECT result_version_id FROM v_decision_current WHERE sample_label='S002'"
    ).fetchone()
    assert vid is not None
    # Simula um não avaliável substituindo a decisão vigente de S002.
    conn.execute("UPDATE decision SET is_current=false WHERE result_version_id=%s", (vid[0],))
    conn.execute(
        "INSERT INTO decision (result_version_id, criteria_table_id, eta_table_id, rule_text, "
        "target_traceability, comparison_reason, outcome, justification, engine_version, "
        "created_by) SELECT result_version_id, criteria_table_id, eta_table_id, rule_text, "
        "target_traceability, comparison_reason, 'nao_avaliavel', 'teste', engine_version, 't' "
        "FROM decision WHERE result_version_id=%s ORDER BY id DESC LIMIT 1",
        (vid[0],),
    )
    [fora] = monthly_report(conn)
    assert fora.nao_avaliaveis == 1 and fora.denominador == 2
    [nc] = monthly_report(conn, unassessed="nao_conforme")
    assert nc.denominador == 3 and nc.conformes == 1 and nc.nao_avaliaveis_nao_conformes == 1
    [c] = monthly_report(conn, unassessed="conforme")
    assert c.denominador == 3 and c.conformes == 2
    with pytest.raises(ValueError):
        monthly_report(conn, unassessed="talvez")


def test_alterar_data_exige_motivo_e_guarda_historico(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    keys = _setup(conn, tmp_path)
    with pytest.raises(ValueError, match="motivo"):
        set_treatment_date(
            conn,
            scheme_id=keys["scheme"],
            round_label="25/1",
            treated_on=date(2025, 4, 2),
            actor="JC",
        )
    set_treatment_date(
        conn,
        scheme_id=keys["scheme"],
        round_label="25/1",
        treated_on=date(2025, 4, 2),
        note="Data mal registada",
        actor="JC",
    )
    [row] = monthly_report(conn)
    assert row.period == date(2025, 4, 1)
    assert conn.execute("SELECT count(*) FROM round_treatment").fetchone() == (2,)
    assert monthly_report(conn, year=2024) == []
    [d] = treatment_dates(conn)
    assert d["treated_on"] == date(2025, 4, 2) and d["changes"] == 2 and d["results"] == 4


def test_ensaio_sem_data_fica_por_tratar(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _setup(conn, tmp_path, treated=False)
    assert monthly_report(conn) == []
    [d] = treatment_dates(conn)
    assert d["scheme_code"] == "L2" and d["treated_on"] is None


def test_excel(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _setup(conn, tmp_path)
    data = report_xlsx(monthly_report(conn), unassessed="fora", generated_by="JC")
    wb = load_workbook(BytesIO(data))
    ws = wb["Relatório mensal"]
    headers = [c.value for c in ws[1]]
    assert headers[0] == "Mês" and "Respostas tratadas" in headers
    assert ws["A2"].value == "2025-03" and ws["K2"].value == 3 and ws["C2"].value == 2025
    assert str(ws.cell(2, len(headers) - 1).value).startswith("=IF(K2=0")
    assert "Notas" in wb.sheetnames


def test_ano_de_referencia_distinto_do_tratamento_e_ensaio_por_importar(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    keys = _setup(conn, tmp_path, treated=False)
    # 25/1 tratado só em Janeiro do ano seguinte; 25/4 ainda não importado.
    set_treatment_date(
        conn, scheme_id=keys["scheme"], round_label="25/1", treated_on=date(2026, 1, 15), actor="JC"
    )
    set_treatment_date(
        conn,
        scheme_id=keys["scheme"],
        round_label="25/4",
        treated_on=date(2025, 12, 3),
        reference_year=2025,
        actor="JC",
    )
    [row] = monthly_report(conn, year=2026)
    assert row.period == date(2026, 1, 1) and row.reference_year == 2025
    assert monthly_report(conn, year=2025) == []  # o 25/4 não tem resultados
    assert [r.period for r in monthly_report(conn, reference_year=2025)] == [date(2026, 1, 1)]
    dates = {d["round_label"]: d for d in treatment_dates(conn)}
    assert dates["25/4"]["results"] == 0 and dates["25/4"]["reference_year"] == 2025
    with pytest.raises(ValueError, match="ano de referência"):
        set_treatment_date(
            conn,
            scheme_id=keys["scheme"],
            round_label="Ronda A",
            treated_on=date(2025, 1, 1),
            actor="JC",
        )
