"""Tratamento de falhas (27/12/2026): lista única, cronologia, edição com registo, próxima ronda."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from lq_synth import make_file, page, report

from aeq.api.app import app
from aeq.api.deps import get_conn
from aeq.services.evaluator import evaluate_current
from aeq.services.importer import import_labquality_pdf

CONFIG = Path(__file__).resolve().parents[3] / "config"
CRIT = CONFIG / "criterios_desempenho_2026-12-15.csv"
ETA = CONFIG / "eta" / "eta_limites_2026-12-15.csv"
JC, MA = {"X-AEQ-Utilizador": "JC"}, {"X-AEQ-Utilizador": "MA"}
ANALYTICAL = "analítica/metodológica"


@pytest.fixture
def client(
    conn: psycopg.Connection[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """25/1: S001 em falha e S002 aceitável."""
    monkeypatch.setenv("AEQ_AUTH_MODE", "dev")
    p = page("S-Chol", [("S001", "5.00", "6.00"), ("S002", "4.00", "4.10")])
    p.history[0] = p.history[0].model_copy(
        update={"diff_pct_literal": "20.0%", "z_literal": "4.00"}
    )
    import_labquality_pdf(
        conn,
        make_file(tmp_path, "a.pdf", b"a"),
        storage_dir=tmp_path,
        actor="t",
        report=report([p]),
    )
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")

    def _conn() -> Iterator[psycopg.Connection[Any]]:
        yield conn

    app.dependency_overrides[get_conn] = _conn
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _ids(client: TestClient) -> tuple[int, int]:
    rows = client.get("/api/resultados", headers=JC).json()
    assert [r["treatment"] for r in rows] == ["por_tratar", None]
    return rows[0]["result_key_id"], rows[1]["result_key_id"]


def _state(client: TestClient, rk: int) -> str | None:
    state: str | None = client.get(f"/api/resultados/{rk}", headers=JC).json()["treatment"]
    return state


def test_comentario_em_resultado_aceitavel_editado_por_outra_pessoa(client: TestClient) -> None:
    fail, ok = _ids(client)
    url = f"/api/resultados/{ok}/comentarios"
    c1 = client.post(url, json={"text": "Lote novo", "event_date": "2025-02-01"}, headers=JC)
    assert c1.status_code == 201
    first = c1.json()["id"]
    same = {"text": "Lote novo", "event_date": "2025-02-01", "supersedes_id": first}
    r = client.post(url, json=same, headers=MA)
    assert r.status_code == 422
    assert "Sem alterações" in r.json()["detail"]
    c2 = client.post(url, json={"text": "Lote novo 123", "supersedes_id": first}, headers=MA)
    assert c2.status_code == 201

    d = client.get(f"/api/resultados/{ok}", headers=JC).json()
    assert d["treatment"] is None  # continua aceitável, sem nada a tratar
    (ev,) = d["cronologia"]
    assert (ev["tipo"], ev["texto"], ev["autor"], ev["editado_por"]) == (
        "comentario",
        "Lote novo 123",
        "JC",
        "MA",
    )
    assert ev["editavel"] and ev["id"] == c2.json()["id"] and ev["editado_em"]
    assert [(v["texto"], v["autor"], v["data_facto"]) for v in ev["versoes"]] == [
        ("Lote novo", "JC", "2025-02-01")
    ]
    items = client.get("/api/tratamento", headers=JC).json()["resultados"]
    assert {i["result_key_id"] for i in items} == {fail, ok}


def test_falha_do_registo_a_conclusao(client: TestClient) -> None:
    fail, _ = _ids(client)
    client.post(f"/api/resultados/{fail}/comentarios", json={"text": "Visto"}, headers=JC)
    assert _state(client, fail) == "por_tratar"  # comentar não é tratar

    body = {
        "description": "Colesterol",
        "result_key_ids": [fail],
        "category": ANALYTICAL,
        "subcategory": "",  # o formulário envia vazio: não é uma alteração a registar
        "root_cause": "Calibração",
    }
    cid = client.post("/api/casos", json=body, headers=JC).json()["id"]
    assert _state(client, fail) == "em_tratamento"
    again = client.post("/api/casos", json=body, headers=JC)
    assert again.status_code >= 400 and "já em tratamento" in again.json()["detail"]

    # Guardar valores iguais não acrescenta nada à cronologia.
    before = client.get(f"/api/casos/{cid}", headers=JC).json()["cronologia"]
    same = {"root_cause": "Calibração", "subcategory": ""}
    client.patch(f"/api/casos/{cid}", json=same, headers=JC)
    assert client.get(f"/api/casos/{cid}", headers=JC).json()["cronologia"] == before

    client.patch(f"/api/casos/{cid}", json={"status": "verificacao_eficacia"}, headers=JC)
    assert _state(client, fail) == "aguarda_ronda"
    act = {"kind": "correctiva", "description": "Recalibrar", "owner": "JC", "done": True}
    assert client.post(f"/api/casos/{cid}/accoes", json=act, headers=MA).status_code == 201
    assert _state(client, fail) == "aguarda_ronda"  # registar a acção não tira da espera
    case = client.get(f"/api/casos/{cid}", headers=JC).json()
    assert case["pendentes_fecho"] == ["avaliação de impacto nos doentes por registar"]
    client.patch(f"/api/casos/{cid}", json={"patient_impact": "Sem impacto"}, headers=JC)
    assert client.post(f"/api/casos/{cid}/fechar", headers=JC).status_code == 200
    assert _state(client, fail) == "tratada"

    # Depois de fechado continua a poder comentar-se e editar-se o comentário.
    late = client.post(
        f"/api/resultados/{fail}/comentarios",
        json={"text": "Confirmado", "event_date": "2025-01-02"},
        headers=JC,
    )
    assert late.status_code == 201
    line = client.get(f"/api/resultados/{fail}", headers=JC).json()["cronologia"]
    texts = [e["texto"] for e in line]
    assert {"Visto", "Confirmado"} <= set(texts)
    assert texts[0] == "Confirmado"  # ordena pela data do facto, não pela do registo
    assert "Tratamento concluído" in texts
    assert "Causa provável: Calibração" in texts
    assert any("Recalibrar" in t and "concluída" in t for t in texts)
    assert all(e["autor"] and e["em"] for e in line)


def test_nota_de_caso_editada_e_congelada_ao_fechar(client: TestClient) -> None:
    body = {
        "description": "Não enviado",
        "scheme_code": "L2",
        "round_label": "25/9",
        "category": "administrativa/processual",
        "root_cause": "Esquecimento",
    }
    cid = client.post("/api/casos", json=body, headers=JC).json()["id"]
    url = f"/api/casos/{cid}/notas"
    n1 = client.post(url, json={"text": "Falei com o turno"}, headers=JC).json()["id"]
    n2 = client.post(url, json={"text": "Falei com o turno B", "supersedes_id": n1}, headers=MA)
    assert n2.status_code == 201
    case = client.get(f"/api/casos/{cid}", headers=JC).json()
    assert [n["text"] for n in case["notas"]] == ["Falei com o turno B"]
    note = next(e for e in case["cronologia"] if e["tipo"] == "nota")
    assert note["editado_por"] == "MA" and note["editavel"]
    client.post(f"/api/casos/{cid}/fechar", headers=JC)
    note = next(
        e
        for e in client.get(f"/api/casos/{cid}", headers=JC).json()["cronologia"]
        if e["tipo"] == "nota"
    )
    assert not note["editavel"]
    cases = client.get("/api/tratamento", headers=JC).json()["casos"]
    assert [(c["id"], c["estado"], c["result_key_ids"]) for c in cases] == [(cid, "tratada", [])]
    # O histórico de um analito não traz casos sem resultado.
    assert client.get("/api/tratamento?analito=999", headers=JC).json() == {
        "resultados": [],
        "casos": [],
    }


def test_ronda_seguinte_aparece_no_caso(
    client: TestClient, conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    fail, _ = _ids(client)
    cid = client.post(
        "/api/casos", json={"description": "Falha", "result_key_ids": [fail]}, headers=JC
    ).json()["id"]
    url = f"/api/casos/{cid}"
    assert client.get(url, headers=JC).json()["rondas_seguintes"] == []
    p = page("S-Chol", [("S001", "5.00", "5.05")])
    p.history = [h.model_copy(update={"round_label": "25/2"}) for h in p.history]
    rep = report([p]).model_copy(update={"round_number": 2, "current_round_label": "25/2"})
    import_labquality_pdf(
        conn,
        make_file(tmp_path, "b.pdf", b"b"),
        storage_dir=tmp_path,
        actor="t",
        report=rep,
    )
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    (nxt,) = client.get(url, headers=JC).json()["rondas_seguintes"]
    assert (nxt["programa"], nxt["resultados"], nxt["aceitaveis"], nxt["falhas"]) == ("L2", 1, 1, 0)
    (item,) = client.get("/api/tratamento", headers=JC).json()["casos"]
    assert item["rondas_seguintes"] == [nxt]
