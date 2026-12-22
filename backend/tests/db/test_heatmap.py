"""Mapas de calor do Pareto: contagem, «sem dados» ≠ 0 falhas e ano de referência."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import psycopg
import pytest
from test_report import _setup

from aeq.services import records
from aeq.services.heatmap import annual_map, cell, global_map
from aeq.services.performance import performance
from aeq.services.report import set_treatment_date

ANO = {"date_from": date(2025, 1, 1), "date_to": date(2025, 12, 31)}


def _row(**over: Any) -> dict[str, Any]:
    base = {
        "result_key_id": 1,
        "programa": "L77",
        "ronda": "25/3",
        "amostra": "S001",
        "codigo_edeia": 368,
        "nome": "Leucócitos",
        "equipamento": "CRL-511",
        "equipamento_modelo": "XR",
        "no_denominador": True,
        "falha_metodo": False,
        "contagem": "avaliado",
        "bias_pct": None,
        "eta_pct": None,
        "sdi": None,
        "causa": None,
    }
    return {**base, **over}


def test_celula_sem_dados_nao_e_zero_falhas() -> None:
    assert cell([]) is None
    zero = cell([_row()])
    assert zero is not None and (zero["falhas"], zero["n"]) == (0, 1)
    pend = cell([_row(no_denominador=False, contagem="pendente (avaliação técnica)")])
    assert pend is not None and pend["n"] == 0 and pend["pendentes"] == 1
    assert pend["taxa_pct"] is None and pend["ic95_pct"] is None


def test_celula_assinala_amostra_medida_em_varios_equipamentos() -> None:
    c = cell([_row(), _row(equipamento="CRL-512")])
    assert c is not None and c["amostras_repetidas"] is True
    c = cell([_row(), _row(amostra="S002")])
    assert c is not None and c["amostras_repetidas"] is False


def test_visao_global_conta_como_o_pareto(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    keys = _setup(conn, tmp_path)
    m = global_map(conn, **ANO)
    p = performance(conn, **ANO)
    assert (m["total"]["falhas"], m["total"]["n"]) == (p["total"]["falhas"], p["total"]["n"])
    assert (m["total"]["falhas"], m["total"]["n"]) == (1, 3)
    (area,) = m["subareas"]
    (analyte,) = area["analitos"]
    assert len(analyte["celulas"]) == len(m["colunas"]) == 1
    assert analyte["celulas"][0]["resultados_falha"][0]["result_key_id"] == keys["S001"]
    assert analyte["total"]["outros_fora"] == 1  # S004 não submetida
    # Causa administrativa: não é falha do método, mas continua avaliada.
    cid = records.open_case(conn, author="JC", description="S001", result_key_ids=[keys["S001"]])
    records.update_case(conn, cid, actor="JC", category="administrativa/processual")
    t = global_map(conn, **ANO)["total"]
    assert (t["falhas"], t["n"], t["nao_imputaveis"]) == (0, 3, 1)


def test_evolucao_anual_usa_o_ano_de_referencia(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    keys = _setup(conn, tmp_path, treated=False)
    vazio = annual_map(conn, trial="L2")
    assert vazio["anos"] == [] and vazio["ensaios_sem_data_tratamento"] == ["L2 25/1"]
    set_treatment_date(
        conn,
        scheme_id=keys["scheme"],
        round_label="25/1",
        treated_on=date(2026, 1, 8),
        reference_year=2025,
        actor="JC",
    )
    m = annual_map(conn)
    assert m["ensaio"] == "L2" and m["anos"] == [{"ano": 2025, "rondas": ["25/1"]}]
    (line,) = m["linhas"]
    assert line["distinguir"] is False
    assert (line["celulas"][0]["falhas"], line["celulas"][0]["n"]) == (1, 3)
    with pytest.raises(ValueError, match="Ensaio sem resultados"):
        annual_map(conn, trial="X9")
