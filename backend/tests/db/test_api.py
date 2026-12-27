"""Fatia D: API HTTP sobre a base de testes (cada teste numa transacção revertida)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from lq_synth import make_file as _file
from lq_synth import page as _page
from lq_synth import report as _report

from aeq.api.app import app
from aeq.api.deps import get_conn
from aeq.services.evaluator import evaluate_current
from aeq.services.importer import import_labquality_pdf

CONFIG = Path(__file__).resolve().parents[3] / "config"
CRIT = CONFIG / "criterios_desempenho_2026-12-15.csv"
ETA = CONFIG / "eta" / "eta_limites_2026-12-15.csv"
H = {"X-AEQ-Utilizador": "JC"}


@pytest.fixture
def client(
    conn: psycopg.Connection[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setenv("AEQ_AUTH_MODE", "dev")
    page = _page("S-Chol", [("S001", "5.00", "6.00"), ("S002", "4.00", "4.10")])
    page.history[0] = page.history[0].model_copy(
        update={"diff_pct_literal": "20.0%", "z_literal": "4.00"}
    )
    import_labquality_pdf(
        conn,
        _file(tmp_path, "a.pdf", b"a"),
        storage_dir=tmp_path,
        actor="t",
        report=_report([page]),
    )
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")

    def _conn() -> Iterator[psycopg.Connection[Any]]:
        yield conn

    app.dependency_overrides[get_conn] = _conn
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_sem_modo_dev_cabecalho_nao_autentica(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AEQ_AUTH_MODE")
    assert client.get("/api/programas", headers=H).status_code == 401


def test_sem_utilizador_recusa(client: TestClient) -> None:
    assert client.get("/api/programas").status_code == 401


def test_leitura_resultados_decimais_como_texto(client: TestClient) -> None:
    rows = client.get("/api/resultados", params={"programa": "L2"}, headers=H).json()
    assert [(r["sample_label"], r["outcome"]) for r in rows] == [
        ("S001", "falha"),
        ("S002", "aceitavel"),
    ]
    s1 = rows[0]
    assert s1["value_numeric"] == "6.00" and s1["target_numeric"] == "5.00"
    assert s1["bias_pct"] == "20.0" and s1["sdi"] == "4.00" and s1["decision_group"] == "peer"
    assert s1["metrics_literal"]["all"]["n"] == "90"
    only_fail = client.get("/api/resultados", params={"decisao": "falha"}, headers=H).json()
    assert len(only_fail) == 1
    resumo = client.get("/api/resumo", headers=H).json()
    assert resumo["pendentes"] == 1
    assert {r["outcome"]: r["n"] for r in resumo["por_decisao"]} == {"aceitavel": 1, "falha": 1}


def test_fluxo_comentario_caso_accao(client: TestClient) -> None:
    rk = client.get("/api/pendentes", headers=H).json()[0]["result_key_id"]
    r = client.post(
        f"/api/resultados/{rk}/comentarios", json={"text": "Rever calibração"}, headers=H
    )
    assert r.status_code == 201
    case = client.post(
        "/api/casos", json={"description": "Colesterol S001", "result_key_ids": [rk]}, headers=H
    ).json()["id"]
    assert client.get("/api/pendentes", headers=H).json() == []
    assert (
        client.patch(
            f"/api/casos/{case}",
            json={
                "category": "analítica/metodológica",
                "root_cause": "Deriva de calibração",
                "patient_impact": "Sem impacto (CIQ conforme)",
            },
            headers=H,
        ).status_code
        == 200
    )
    bad = client.post(f"/api/casos/{case}/fechar", headers=H)
    assert bad.status_code == 422 and "correctiva" in bad.json()["detail"]
    aid = client.post(
        f"/api/casos/{case}/accoes",
        json={"kind": "correctiva", "description": "Recalibrar", "owner": "JC"},
        headers=H,
    ).json()["id"]
    assert (
        client.post(
            f"/api/casos/{case}/notas",
            json={"text": "Contacto com o fabricante", "event_date": "2025-06-02"},
            headers=H,
        ).status_code
        == 201
    )
    hip = client.get(f"/api/resultados/{rk}/hipoteses", headers=H)
    assert hip.status_code == 200 and isinstance(hip.json(), list)
    pend = client.get(f"/api/casos/{case}", headers=H).json()
    assert [n["text"] for n in pend["notas"]] == ["Contacto com o fabricante"]
    assert pend["status"] == "accao_definida"  # registar a acção faz avançar o estado
    assert pend["pendentes_fecho"] == ["nenhuma acção correctiva concluída"]
    assert (
        client.post(f"/api/accoes/{aid}/concluir", json={"effective": None}, headers=H).status_code
        == 200
    )
    assert client.get(f"/api/casos/{case}", headers=H).json()["pendentes_fecho"] == []
    assert (
        client.post(f"/api/accoes/{aid}/eficacia", json={"effective": True}, headers=H).status_code
        == 200
    )
    assert client.post(f"/api/casos/{case}/fechar", headers=H).status_code == 200

    detail = client.get(f"/api/casos/{case}", headers=H).json()
    assert detail["status"] == "fechado" and detail["closed_by"] == "JC"
    assert [h["operation"] for h in detail["historico"]] == ["INSERT", "UPDATE", "UPDATE", "UPDATE"]
    res = client.get(f"/api/resultados/{rk}", headers=H).json()
    assert res["comentarios"][0]["author"] == "JC" and res["casos"][0]["status"] == "fechado"
    assert res["decisoes"][0]["eta_file"] == ETA.name
    assert res["alvo"]["target_assignment"] == "media_apos_exclusao_3sd"
    assert res["alvo"]["commutability"] == "desconhecida"


def test_falha_administrativa_por_ensaio(client: TestClient) -> None:
    r = client.post(
        "/api/casos",
        json={
            "description": "Não submetido no prazo",
            "scheme_code": "L2",
            "round_label": "25/2",
            "category": "administrativa/processual",
            "subcategory": "não submissão (esquecimento no envio)",
        },
        headers=H,
    )
    assert r.status_code == 201
    ev = client.post(
        "/api/ocorrencias",
        json={
            "scheme_code": "L2",
            "round_label": "25/1",
            "kind": "transporte",
            "effect": "so_registo",
            "text": "Atraso de 2 dias na entrega",
        },
        headers=H,
    )
    assert ev.status_code == 201
    listed = client.get("/api/ocorrencias", headers=H).json()
    assert listed[0]["author"] == "JC" and listed[0]["scheme_code"] == "L2"
    assert client.get("/api/programas/inexistente", headers=H).status_code == 404


def test_serie_do_analito(client: TestClient) -> None:
    code = client.get("/api/resultados", headers=H).json()[0]["analyte_code"]
    serie = client.get(f"/api/analitos/{code}/serie", headers=H).json()
    assert len(serie["pontos"]) == 2
    assert client.get("/api/analitos/999999/serie", headers=H).status_code == 404


def test_relatorio_mensal_json_e_excel(client: TestClient) -> None:
    assert client.get("/api/relatorio", headers=H).json() == []  # ainda sem data de tratamento
    [pending] = client.get("/api/datas-tratamento", headers=H).json()
    assert pending["treated_on"] is None
    ok = client.post(
        "/api/datas-tratamento",
        json={"scheme_code": "L2", "round_label": "25/1", "treated_on": "2025-05-12"},
        headers=H,
    )
    assert ok.status_code == 201
    again = client.post(
        "/api/datas-tratamento",
        json={"scheme_code": "L2", "round_label": "25/1", "treated_on": "2025-05-13"},
        headers=H,
    )
    assert again.status_code == 422
    rows = client.get("/api/relatorio", params={"ano": 2025}, headers=H).json()
    assert len(rows) == 1
    r = rows[0]
    assert r["period"] == "2025-05"
    assert r["denominador"] == 2 and r["conformes"] == 1 and r["pct_conformes"] == "50.0"
    assert (
        client.get("/api/relatorio", params={"nao_avaliaveis": "x"}, headers=H).status_code == 422
    )
    x = client.get("/api/relatorio.xlsx", params={"ano": 2025}, headers=H)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert "attachment" in x.headers["content-disposition"]


def test_pesquisa_analitos(client: TestClient, conn: psycopg.Connection[Any]) -> None:
    conn.execute(
        "INSERT INTO aeq.scheme_analyte (scheme_id, edeia_code, parameter) "
        "SELECT id, x.c, x.n FROM aeq.scheme, "
        "(VALUES ('8', 'Colesterol'), ('1', 'Glicose')) x(c, n) "
        "WHERE code = 'L2'"
    )
    idx = client.get("/api/pesquisa-analitos", headers=H).json()
    [a] = idx["com_resultados"]
    assert a["code"] == 8 and a["programas"] == ["L2"] and a["nomes_organizador"] == ["S-Chol"]
    # Uma amostra em falha e outra aceitável: a ronda mostra a decisão mais grave.
    assert a["ultima"] == {"programa": "L2", "ronda": "25/1", "decisao": "falha"}
    # O colesterol já tem resultados: não aparece como «inscrito sem resultados».
    assert idx["sem_resultados"] == [{"code": "1", "name": "Glicose", "programas": ["L2"]}]
    assert client.get("/api/pesquisa-analitos").status_code == 401


def test_relatorio_periodo_e_comprovativo(client: TestClient) -> None:
    client.post(
        "/api/datas-tratamento",
        json={"scheme_code": "L2", "round_label": "25/1", "treated_on": "2025-05-12"},
        headers=H,
    )
    q = {"desde": "2025-01-01", "ate": "2025-12-31"}
    rep = client.get("/api/relatorio-periodo", params=q, headers=H).json()
    s = rep["resumo"]
    assert s["resultados_avaliados"] == 2 and s["falhas"] == 1 and s["pct_falhas"] == "50.0"
    assert rep["titulo"].startswith("Relatório")
    # Área, período e responsável estão no cabeçalho: a lista começa nos totais.
    assert rep["primeira_pagina"][0][0] == "N.º total de resultados avaliados"
    code = rep["resultados"][0]["codigo_edeia"]
    comp = client.get("/api/relatorio-periodo", params={**q, "analito": code}, headers=H).json()
    assert comp["titulo"].startswith("Comprovativo")
    assert comp["destaque"][0][0] == "Analito" and comp["indicadores"][1]["alerta"] is True
    assert client.get("/api/equipamentos-com-resultados", headers=H).status_code == 200
    bad = client.get("/api/relatorio-periodo", params={**q, "finalidade": "x"}, headers=H)
    assert bad.status_code == 422
    [a] = client.get("/api/analitos-com-resultados", headers=H).json()
    assert a["code"] == code and a["programas"] == ["L2"]
    pdf = client.get("/api/relatorio-periodo.pdf", params={**q, "analito": code}, headers=H)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert "comprovativo_aeq_2025-01-01_2025-12-31.pdf" in pdf.headers["content-disposition"]
    x = client.get("/api/relatorio-periodo.xlsx", params=q, headers=H)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    bad = client.get(
        "/api/relatorio-periodo", params={"desde": "2025-12-31", "ate": "2025-01-01"}, headers=H
    )
    assert bad.status_code == 422


def test_catalogo_core_leitura(client: TestClient, conn: psycopg.Connection[Any]) -> None:
    load = conn.execute(
        "INSERT INTO catalog_load (kind, file_name, file_sha256, loaded_by, n_rows, n_new, "
        "n_changed, n_deactivated, n_reactivated) VALUES ('core_analysis', 'x.xlsx', %s, 'JC', "
        "1, 1, 0, 0, 0) RETURNING id",
        ("0" * 64,),
    ).fetchone()
    assert load is not None
    conn.execute(
        "INSERT INTO core_analysis (edeia_code, sigla, name, created_load_id, updated_load_id) "
        "VALUES ('128H', 'Teste', 'Análise com sufixo', %s, %s)",
        (load[0], load[0]),
    )
    r = client.get("/api/catalogo/analises", params={"q": "sufixo"}, headers=H)
    assert r.status_code == 200
    assert [a["edeia_code"] for a in r.json()] == ["128H"]
    assert client.get("/api/catalogo/cargas", headers=H).json()[0]["file_name"] == "x.xlsx"


def test_equipamentos_leitura(client: TestClient, conn: psycopg.Connection[Any]) -> None:
    conn.execute("INSERT INTO instrument (internal_number, model) VALUES ('CRL-999', 'c702')")
    r = client.get("/api/equipamentos", headers=H)
    assert r.status_code == 200
    eq = next(e for e in r.json() if e["internal_number"] == "CRL-999")
    assert eq["plan"] == []


def test_equipamentos_gestao_admin(client: TestClient) -> None:
    body = {
        "internal_number": "CRL-950",
        "model": "c702",
        "serial_number": "X-1",
        "reason": "teste de criação",
    }
    r = client.post("/api/equipamentos", json=body, headers=H)
    assert r.status_code == 201
    iid = r.json()["id"]
    r = client.patch(f"/api/equipamentos/{iid}", json={"notes": "OBS", "reason": "x"}, headers=H)
    assert r.status_code == 422 and "motivo" in r.json()["detail"]
    r = client.post(
        f"/api/equipamentos/{iid}/fim-servico",
        json={"service_end": "2026-12-01", "reason": "substituído"},
        headers=H,
    )
    assert r.status_code == 200
    d = client.get(f"/api/equipamentos/{iid}", headers=H).json()
    assert d["obsolete"] is True and d["historico"][0]["changed_by"] == "JC"
    fora = client.get("/api/equipamentos", params={"estado": "fora_de_servico"}, headers=H)
    assert any(e["id"] == iid for e in fora.json())
    r = client.post(
        f"/api/equipamentos/{iid}/eliminar", json={"reason": "criado por engano"}, headers=H
    )
    assert r.status_code == 200
    todos = client.get("/api/equipamentos", params={"estado": "todos"}, headers=H).json()
    assert all(e["id"] != iid for e in todos)


def test_decisao_final_so_em_avaliacao_tecnica(client: TestClient) -> None:
    """A decisão final só se regista sobre «requer avaliação técnica»; uma falha automática
    é recusada (19/12/2026)."""
    rows = client.get("/api/resultados", params={"decisao": "falha"}, headers=H).json()
    r = client.post(
        f"/api/resultados/{rows[0]['result_key_id']}/decisao-final",
        json={"outcome": "aceitavel", "justification": "justificação suficientemente longa"},
        headers=H,
    )
    assert r.status_code == 422


def test_decisao_final_api(
    conn: psycopg.Connection[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lq_synth import stats as _stats

    monkeypatch.setenv("AEQ_AUTH_MODE", "dev")
    page = _page("S-Chol", [("S001", "5.00", "6.00")])
    page.blocks = [
        b.model_copy(
            update={
                "peer": _stats("Peer", "5.00", "3"),
                "all_methods": _stats("All methods", "5.00", "5"),
            }
        )
        for b in page.blocks
    ]
    page.history = [
        h.model_copy(update={"diff_pct_literal": "20.0%", "z_literal": None}) for h in page.history
    ]
    import_labquality_pdf(
        conn,
        _file(tmp_path, "t.pdf", b"t"),
        storage_dir=tmp_path,
        actor="t",
        report=_report([page]),
    )
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")

    def _conn() -> Iterator[psycopg.Connection[Any]]:
        yield conn

    app.dependency_overrides[get_conn] = _conn
    try:
        c = TestClient(app)
        (row,) = c.get("/api/resultados", headers=H).json()
        assert row["outcome"] == "avaliacao_tecnica" and row["final_outcome"] is None
        rk = row["result_key_id"]
        bad = c.post(
            f"/api/resultados/{rk}/decisao-final",
            json={"outcome": "talvez", "justification": "justificação suficientemente longa"},
            headers=H,
        )
        assert bad.status_code == 422
        ok = c.post(
            f"/api/resultados/{rk}/decisao-final",
            json={"outcome": "aceitavel", "justification": "grupo pequeno; CIQ sem desvios"},
            headers=H,
        )
        assert ok.status_code == 201
        (row,) = c.get("/api/resultados", headers=H).json()
        assert row["final_outcome"] == "aceitavel"
        det = c.get(f"/api/resultados/{rk}", headers=H).json()
        (fd,) = det["decisoes_finais"]
        assert fd["reviewer"] == "JC" and fd["decisao_vigente"] is True
    finally:
        app.dependency_overrides.clear()


def test_desempenho_pareto(client: TestClient) -> None:
    """Pareto: mesma contagem do relatório por período, taxa com N e IC de Wilson."""
    client.post(
        "/api/datas-tratamento",
        json={"scheme_code": "L2", "round_label": "25/1", "treated_on": "2025-05-12"},
        headers=H,
    )
    q = {"desde": "2025-01-01", "ate": "2025-12-31"}
    perf = client.get("/api/desempenho", params=q, headers=H).json()
    assert perf["total"]["n"] == 2 and perf["total"]["falhas"] == 1
    assert perf["total"]["taxa_pct"] == "50.0" and perf["anos"] == [2025]
    (g,) = perf["grupos"]
    assert g["n"] == 2 and g["falhas"] == 1 and g["acumulado_pct"] == "100.0"
    assert g["ic95_pct"] == ["9.5", "90.5"]  # Wilson 1/2
    assert g["bias_eta_max"] is not None and g["por_ano"][0]["falhas"] == 1
    eq = client.get("/api/desempenho", params={**q, "dimensao": "equipamento"}, headers=H).json()
    assert eq["total"]["n"] == 2
    x = client.get("/api/desempenho.xlsx", params=q, headers=H)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    bad = client.get("/api/desempenho", params={**q, "dimensao": "x"}, headers=H)
    assert bad.status_code == 400


def test_mapa_calor(client: TestClient) -> None:
    client.post(
        "/api/datas-tratamento",
        json={"scheme_code": "L2", "round_label": "25/1", "treated_on": "2025-05-12"},
        headers=H,
    )
    q = {"desde": "2025-01-01", "ate": "2025-12-31"}
    g = client.get("/api/mapa-calor/global", params=q, headers=H).json()
    assert (g["total"]["falhas"], g["total"]["n"]) == (1, 2)
    assert g["total"]["taxa_pct"] == "50.0"
    a = client.get("/api/mapa-calor/anual", params={"ensaio": "L2"}, headers=H).json()
    assert [y["ano"] for y in a["anos"]] == [2025]
    url = "/api/mapa-calor/anual"
    assert client.get(url, params={"ensaio": "X9"}, headers=H).status_code == 400
    assert client.get(url).status_code == 401
    trocadas = {"desde": "2025-12-31", "ate": "2025-01-01"}
    assert client.get("/api/mapa-calor/global", params=trocadas, headers=H).status_code == 400


def test_sigma_falha_por_classificar_fica_pendente(client: TestClient) -> None:
    """Sigma: a falha só entra em N com decisão sobre a causa; «Só falhas» não existe na
    população (o filtro é só de detalhe). Mesma resposta, uma oportunidade."""
    client.post(
        "/api/datas-tratamento",
        json={"scheme_code": "L2", "round_label": "25/1", "treated_on": "2025-05-12"},
        headers=H,
    )
    q = {"desde": "2025-01-01", "ate": "2025-12-31"}
    s = client.get("/api/sigma", params=q, headers=H).json()
    r = s["resumo"]
    assert (r["T"], r["N"], r["F"], r["pendentes"]) == (2, 1, 0, 1)
    assert r["estado"] == "provisório" and s["reconciliacao"]["identidade_ok"] is True
    assert s["reconciliacao"]["relatorio_falhas"] == 1  # o indicador vigente não muda
    assert r["sigma"]["status"] == "zero_failures" and r["sigma"]["ci_p"] is not None
    assert [g["subarea"] for g in s["grupos"]] == ["(sem subárea)"]  # sem área no catálogo
    assert "independentes" in s["pressupostos"]
    lim = s["limite_plano"]  # pedido de 20/12/2026: 4 % ↔ 3,25 σ, lido de config/sigma
    assert lim["pct_falhas_max"] == 4.0 and round(lim["sigma_min"], 2) == 3.25
    assert any(t.startswith("Limite do Plano AEQ: até 4,0 %") for t in s["resumo_texto"])
    assert [m["mes"] for m in s["serie_mensal"]][4] == "2025-05"
    fail = next(x for x in s["respostas"] if x["classe"] == "pendente")
    case = client.post(
        "/api/casos",
        json={"description": "S001", "result_key_ids": [fail["result_key_id"]]},
        headers=H,
    ).json()["id"]
    client.patch(f"/api/casos/{case}", json={"category": "analítica/metodológica"}, headers=H)
    s = client.get("/api/sigma", params=q, headers=H).json()
    r = s["resumo"]
    assert (r["N"], r["F"], r["pendentes"], r["estado"]) == (2, 1, 0, "final")
    assert r["sigma"]["status"] == "estimated" and r["sigma"]["sigma"] == 1.5  # p = 0,5
    assert s["resumo_texto"][0].startswith("Sigma AEQ por falhas do método: 1,50 σ")
    csv = client.get("/api/sigma.csv", params=q, headers=H)
    assert csv.status_code == 200 and "Em N, falha do método" in csv.text
    x = client.get("/api/sigma.xlsx", params=q, headers=H)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert client.get("/api/sigma", params={**q, "desde": "x"}, headers=H).status_code == 422


def test_relatorio_mensal_v2_e_caracteristicas(client: TestClient) -> None:
    client.post(
        "/api/datas-tratamento",
        json={"scheme_code": "L2", "round_label": "25/1", "treated_on": "2025-05-12"},
        headers=H,
    )
    [m] = client.get("/api/relatorio-mensal/meses", headers=H).json()
    assert (m["ano"], m["mes"], m["nome"]) == (2025, 5, "maio de 2025")
    q = {"ano": 2025, "mes": 5}
    rep = client.get("/api/relatorio-mensal", params=q, headers=H).json()
    assert rep["resumo"]["resultados_avaliados"] == 2 and rep["falhas_sem_caso"] == 1
    assert rep["indicadores"][4] == ["% falhas", "50,0 %"]
    ok = client.post(
        "/api/amostras/caracteristicas",
        json={"programa": "L2", "ronda": "25/1", "amostra": "S001", "caracteristicas": "Soro"},
        headers=H,
    )
    assert ok.status_code == 201 and ok.json()["alterado"] is True
    [a] = client.get(
        "/api/amostras/caracteristicas", params={"programa": "L2", "ronda": "25/1"}, headers=H
    ).json()
    assert a["caracteristicas"] == "Soro" and a["origem"] == "manual"
    pdf = client.get("/api/relatorio-mensal.pdf", params=q, headers=H)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert "relatorio_mensal_aeq_2025-05.pdf" in pdf.headers["content-disposition"]
    x = client.get("/api/relatorio-mensal.xlsx", params=q, headers=H)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert (
        client.get("/api/relatorio-mensal", params={"ano": 2025, "mes": 13}, headers=H).status_code
        == 400
    )
