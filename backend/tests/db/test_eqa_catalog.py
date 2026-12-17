"""Catálogo AEQ: carga da tabela consolidada (simula → aplica), regras de identidade, gestão
pelo perfil admin com motivo e histórico, e API da página «Programas AEQ»."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import openpyxl
import psycopg
import pytest
from fastapi.testclient import TestClient

from aeq.api.app import app
from aeq.api.deps import get_conn
from aeq.services.core_catalog import CatalogError
from aeq.services.eqa_catalog import (
    apply_eqa_load,
    parse_centre,
    parse_organiser,
    plan_eqa_load,
    read_eqa_table,
)
from aeq.services.eqa_catalog_admin import (
    SchemeError,
    set_active,
    set_enrolment,
    update_scheme,
)

HEADER = [
    "sigla_insa",
    "codigo_organizador",
    "codigo_insa",
    "organizador",
    "distribuidor",
    "centro_colaborador",
    "nome_lista_jose",
    "nome_pt_insa",
    "nome_original",
    "lingua_original",
    "grupo_organizador",
    "ensaios_ano",
    "acreditado_17043",
    "eqa3",
    "inscricao_2027",
    "codigo_interno_lab",
]
ROWS: list[list[Any]] = [
    ["LQ", "2200", "LQ-2200", "Labquality (Finlândia)", "INSA (PNAEQ)", None,
     "Lípidos", "Lípidos e Lipoproteínas", "Lipids and lipoproteins", "en",
     "Lipids and lipoproteins", 4, "sim, com excepções", "sim", "sim", "L2"],
    ["EF", "1001", "ECAT-1001", "ECAT Foundation (Países Baixos)", "INSA (PNAEQ)",
     "DEKS (Dinamarca) — avalia os resultados", "Homocisteína", "Homocisteína",
     "Homocysteine", "en", "Homocysteine Programme", 4, None, None, "sim", None],
    ["NEQAS", "3N", None, "UK NEQAS (Reino Unido)", None,
     "UK NEQAS Haematology (inferido do website)", "Hemograma", None,
     "UK NEQAS Full Blood Count", "en", None, 12, None, None, "a confirmar", "N16"],
    ["PNAEQ", "1B", "PNAEQ-1B", "INSA — PNAEQ (Portugal)", "INSA (PNAEQ)", None,
     "Coagulação", "Coagulação", "Coagulação", "pt", None, 8, None, None, "sim", None],
]  # fmt: skip
H = {"X-AEQ-Utilizador": "JC"}


def _xlsx(tmp_path: Path, rows: list[list[Any]] = ROWS, name: str = "t.xlsx") -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Ensaios"
    ws.append(HEADER)
    for r in rows:
        ws.append(r)
    p = tmp_path / name
    wb.save(p)
    return p


def _existing_l2(conn: psycopg.Connection[Any]) -> int:
    """Programa criado pela importação de relatórios (sem código do organizador)."""
    pid = conn.execute(
        "INSERT INTO provider (code, name) VALUES ('LABQUALITY', 'Labquality') "
        "ON CONFLICT (code) DO UPDATE SET code = EXCLUDED.code RETURNING id"
    ).fetchone()[0]  # type: ignore[index]
    return int(
        conn.execute(
            "INSERT INTO scheme (provider_id, code, name) VALUES (%s, 'L2', "
            "'Lipids and lipoproteins') RETURNING id",
            (pid,),
        ).fetchone()[0]  # type: ignore[index]
    )


def _load(conn: psycopg.Connection[Any], path: Path) -> Any:
    items, providers, warnings = read_eqa_table(path)
    return plan_eqa_load(conn, items, providers, warnings)


def test_leitura_organizador_e_centro() -> None:
    assert parse_organiser("Labquality (Finlândia)") == ("Labquality", "Finlândia")
    assert parse_organiser("INSA — PNAEQ (Portugal)") == ("INSA — PNAEQ", "Portugal")
    assert parse_centre("UK NEQAS Haematology (inferido do website)") == (
        "UK NEQAS Haematology",
        True,
        None,
    )
    assert parse_centre("DEKS (Dinamarca) — avalia os resultados") == (
        "DEKS (Dinamarca)",
        False,
        "avalia os resultados",
    )


def test_carga_simula_aplica_e_e_idempotente(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    l2 = _existing_l2(conn)
    path = _xlsx(tmp_path)
    plan = _load(conn, path)
    assert {p.code for p in plan.providers_new} == {"ECAT", "INSA", "UKNEQAS"}
    assert len(plan.new) == 3 and list(plan.changed) == [("LABQUALITY", "2200")]
    assert any("sem código interno" in w for w in plan.warnings)
    assert any("a confirmar" in w for w in plan.warnings)
    load_id = apply_eqa_load(conn, plan, file_name=path.name, sha256="a" * 64, actor="JC")

    # o L2 da importação é o mesmo programa (id mantido), agora com código do organizador
    row = conn.execute(
        "SELECT id, org_code, distributor_code, accreditation, eqa3, rounds_per_year "
        "FROM scheme WHERE code = 'L2'"
    ).fetchone()
    assert row == (l2, "2200", "LQ-2200", "parcial", True, 4)
    neqas = conn.execute(
        "SELECT s.code, s.org_code_by_lab, s.centre_inferred, c.role, c.provider_id IS NOT NULL "
        "FROM scheme s JOIN eqa_centre c ON c.id = s.centre_id WHERE s.org_code = '3N'"
    ).fetchone()
    assert neqas == ("N16", True, True, "gestor", True)
    deks = conn.execute(
        "SELECT c.role, c.provider_id, s.centre_note FROM scheme s "
        "JOIN eqa_centre c ON c.id = s.centre_id WHERE s.org_code = '1001'"
    ).fetchone()
    assert deks == ("colaborador", None, "avalia os resultados")
    enrol = dict(
        conn.execute(
            "SELECT s.org_code, e.status FROM scheme_enrolment e JOIN scheme s "
            "ON s.id = e.scheme_id WHERE e.year = 2027"
        ).fetchall()
    )
    assert enrol == {"2200": "inscrito", "1001": "inscrito", "3N": "a_confirmar",
                     "1B": "inscrito"}  # fmt: skip
    dist = conn.execute(
        "SELECT count(*) FROM scheme s JOIN provider d ON d.id = s.distributor_id "
        "WHERE d.code = 'INSA'"
    ).fetchone()
    assert dist == (3,)
    assert conn.execute(
        "SELECT kind, n_new FROM catalog_load WHERE id = %s", (load_id,)
    ).fetchone() == ("eqa_catalog", 3)
    # recarga do mesmo ficheiro: sem diferenças
    again = _load(conn, path)
    assert again.empty
    with pytest.raises(CatalogError, match="nada a carregar"):
        apply_eqa_load(conn, again, file_name=path.name, sha256="a" * 64, actor="JC")


def test_celula_vazia_nao_apaga_valor(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    plan = _load(conn, _xlsx(tmp_path))
    apply_eqa_load(conn, plan, file_name="t.xlsx", sha256="a" * 64, actor="JC")
    rows = [list(r) for r in ROWS]
    rows[0][15] = None  # código interno L2 apagado no ficheiro
    rows[0][12] = "sim"  # acreditação passa a total
    plan2 = _load(conn, _xlsx(tmp_path, rows, "t2.xlsx"))
    assert plan2.changed[("LABQUALITY", "2200")] == [("accreditation", "parcial", "sim")]
    assert any("code vazio no ficheiro" in w for w in plan2.warnings)


def test_ficheiro_invalido_recusado(tmp_path: Path) -> None:
    dup = [ROWS[0], [*ROWS[1][:15], "L2"]]  # ECAT com o código de um programa Labquality
    with pytest.raises(CatalogError, match="código interno L2 já usado por outro organizador"):
        read_eqa_table(_xlsx(tmp_path, dup))
    # o mesmo código pode agrupar programas do MESMO organizador (ex.: E38 na ECAT)
    group = [[*ROWS[1][:15], "E38"], ["EF", "406", *ROWS[1][2:15], "E38"]]
    items, _, _ = read_eqa_table(_xlsx(tmp_path, group, "g.xlsx"))
    assert [i.values["code"] for i in items] == ["E38", "E38"]
    bad = [["XX", *ROWS[0][1:]]]
    with pytest.raises(CatalogError, match="sigla"):
        read_eqa_table(_xlsx(tmp_path, bad, "b.xlsx"))
    same = [ROWS[0], ROWS[0]]
    with pytest.raises(CatalogError, match="repetido"):
        read_eqa_table(_xlsx(tmp_path, same, "c.xlsx"))


def test_codigo_interno_de_outro_programa_recusado(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _existing_l2(conn)
    rows = [[*ROWS[1][:15], "L2"]]  # ECAT-1001 com o código do L2
    with pytest.raises(CatalogError, match="outro organizador"):
        _load(conn, _xlsx(tmp_path, rows))


def test_gestao_admin_com_motivo_e_historico(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    apply_eqa_load(conn, _load(conn, _xlsx(tmp_path)), file_name="t", sha256="a" * 64,
                   actor="JC")  # fmt: skip
    sid = conn.execute("SELECT id FROM scheme WHERE org_code = '1001'").fetchone()[0]  # type: ignore[index]
    with pytest.raises(SchemeError, match="motivo"):
        update_scheme(conn, sid, {"code": "E8"}, actor="JC", reason="")
    assert update_scheme(conn, sid, {"code": "e8"}, actor="JC", reason="código fornecido") == [
        "code"
    ]
    with pytest.raises(SchemeError, match="outro organizador"):
        sid2 = conn.execute("SELECT id FROM scheme WHERE org_code = '1B'").fetchone()[0]  # type: ignore[index]
        update_scheme(conn, sid2, {"code": "E8"}, actor="JC", reason="teste de duplicado")
    with pytest.raises(SchemeError, match="Sem alterações"):
        update_scheme(conn, sid, {"code": "E8"}, actor="JC", reason="repetido")
    set_enrolment(conn, sid, 2028, "a_confirmar", 4, None, actor="JC", reason="previsão 2028")
    set_active(conn, sid, False, actor="JC", reason="deixa de ser feito")
    hist = conn.execute(
        "SELECT field, new_value, changed_by FROM scheme_history WHERE scheme_id = %s "
        "AND load_id IS NULL ORDER BY id",
        (sid,),
    ).fetchall()
    assert hist == [
        ("code", "E8", "JC"),
        ("inscricao:2028", "a_confirmar (4/ano)", "JC"),
        ("active", "false", "JC"),
    ]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM scheme WHERE id = %s", (sid,))


@pytest.fixture
def client(
    conn: psycopg.Connection[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setenv("AEQ_AUTH_MODE", "dev")
    apply_eqa_load(conn, _load(conn, _xlsx(tmp_path)), file_name="t", sha256="a" * 64,
                   actor="JC")  # fmt: skip

    def _conn() -> Iterator[psycopg.Connection[Any]]:
        yield conn

    app.dependency_overrides[get_conn] = _conn
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_api_catalogo(client: TestClient) -> None:
    rows = client.get("/api/catalogo/programas", headers=H).json()
    assert len(rows) == 4
    neqas = next(r for r in rows if r["org_code"] == "3N")
    assert neqas["enrolments"] == [{"year": 2027, "status": "a_confirmar", "rounds_planned": 12}]
    assert neqas["centre_role"] == "gestor" and neqas["org_code_by_lab"] is True
    # o selector do cabeçalho só mostra programas com resultados importados
    assert client.get("/api/programas", headers=H).json() == []
    provs = {p["code"]: p for p in client.get("/api/catalogo/organizadores", headers=H).json()}
    assert provs["INSA"]["schemes"] == 1 and provs["INSA"]["distributed"] == 3

    sid = neqas["id"]
    r = client.patch(f"/api/catalogo/programas/{sid}", json={"name_pt": "Hemograma"}, headers=H)
    assert r.status_code == 422  # sem motivo
    r = client.patch(
        f"/api/catalogo/programas/{sid}",
        json={"name_pt": "Hemograma completo", "reason": "nome PT do laboratório"},
        headers=H,
    )
    assert r.status_code == 200 and r.json()["alterados"] == ["name_pt"]
    r = client.put(
        f"/api/catalogo/programas/{sid}/inscricoes/2027",
        json={"status": "inscrito", "rounds_planned": 12, "reason": "confirmado pelo JC"},
        headers=H,
    )
    assert r.status_code == 200
    d = client.get(f"/api/catalogo/programas/{sid}", headers=H).json()
    assert d["inscricoes"][0]["status"] == "inscrito"
    assert d["historico"][0]["field"] == "inscricao:2027"
    assert d["historico"][0]["reason"] == "confirmado pelo JC"
    assert d["centre"] == "UK NEQAS Haematology"
    prov = provs["UKNEQAS"]["id"]
    r = client.post(
        "/api/catalogo/programas",
        json={"provider_id": prov, "org_code": "23N", "name": "Novo", "reason": "nova inscrição"},
        headers=H,
    )
    assert r.status_code == 201
    r = client.post(
        "/api/catalogo/programas",
        json={"provider_id": prov, "org_code": "23n", "name": "Dup", "reason": "duplicado"},
        headers=H,
    )
    assert r.status_code == 422 and "organizador" in r.json()["detail"]
