"""Relação programa × código Edeia (aplicação anterior): leitura Windows-1252, criação de
programas em falta, preenchimento do código interno, referências por resolver, componentes de
perfis fora da listagem CORE."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
import pytest

from aeq.services.core_catalog import CatalogError
from aeq.services.eqa_analytes import (
    apply_analytes_load,
    plan_analytes_load,
    read_analytes_csv,
)

HEADER = "\t".join(
    ["organizador", "programa", "codigo_interno", "referencia", "cod_edeia", "parametro", "area",
     "estado_programa_atual"]
)  # fmt: skip
LINES = [
    "LABQUALITY\tLípidos e Lipoproteínas\tL2\t2200\t300\tColesterol\tQuímica\tAtivo",
    "LABQUALITY\tLípidos e Lipoproteínas\tL2\t2200\t301\tTriglicéridos\tQuímica\tAtivo",
    "ECAT\tCFM-I\tE38\t406\t311\tFactor VIII: C\tHematologia\tAtivo",
    "ECAT\tCFM-II\tE38\t407\t1096\tFactor II\tHematologia\tAtivo",
    "INSA\tUrina\tI42\t3Q\t101537\tAspecto urina\tQuímica\tAtivo",
    "QUALITY CLUB\tSPECIFIC IgE\tQ1\tQ1\t900\tIgE específica\tImunologia\tAtivo",
    "ECAT\tHomocysteine\tE67\t416\t555\tHomocisteína\tQuímica\tAtivo",
]


def _csv(tmp_path: Path, lines: list[str] = LINES, name: str = "a.csv") -> Path:
    p = tmp_path / name
    p.write_bytes(("\r\n".join([HEADER, *lines]) + "\r\n").encode("cp1252"))
    return p


def _seed(conn: psycopg.Connection[Any]) -> dict[str, int]:
    ids: dict[str, int] = {}
    for pcode, pname in (
        ("LABQUALITY", "Labquality"),
        ("ECAT", "ECAT Foundation"),
        ("INSA", "INSA"),
    ):
        ids[pcode] = conn.execute(
            "INSERT INTO provider (code, name) VALUES (%s, %s) RETURNING id", (pcode, pname)
        ).fetchone()[0]  # type: ignore[index]
    seed: list[tuple[str, str, str | None, str]] = [
        ("LABQUALITY", "2200", "L2", "Lipids"),
        ("ECAT", "406", None, "Coagulation Factor I"),
        ("ECAT", "407", None, "Coagulation Factor II"),
        ("INSA", "3Q", None, "Urina"),
    ]
    for prov, org, code, name in seed:
        conn.execute(
            "INSERT INTO scheme (provider_id, org_code, code, name, source) "
            "VALUES (%s, %s, %s, %s, 'carga')",
            (ids[prov], org, code, name),
        )
    # catálogo CORE mínimo (a carga regista-o; aqui insere-se directamente)
    load = conn.execute(
        "INSERT INTO catalog_load (kind, file_name, file_sha256, loaded_by, n_rows, n_new, "
        "n_changed, n_deactivated, n_reactivated) VALUES ('core_analysis', 'c', %s, 't', 0, 0, "
        "0, 0, 0) RETURNING id",
        ("b" * 64,),
    ).fetchone()[0]  # type: ignore[index]
    for code, name in (("300", "Colesterol"), ("301", "Triglicéridos"), ("311", "FVIII"),
                       ("1096", "FII"), ("537", "Urina II")):  # fmt: skip
        conn.execute(
            "INSERT INTO core_analysis (edeia_code, sigla, name, created_load_id, "
            "updated_load_id) VALUES (%s, %s, %s, %s, %s)",
            (code, name, name, load, load),
        )
    return ids


PENDING = {("ECAT", "416"): "talvez = ECAT 1001"}


def test_leitura_windows_1252(tmp_path: Path) -> None:
    rows, _ = read_analytes_csv(_csv(tmp_path))
    assert rows[0].programme == "Lípidos e Lipoproteínas"
    assert rows[5].provider == "THERMOFISHER"
    with pytest.raises(CatalogError, match="repetido"):
        read_analytes_csv(_csv(tmp_path, [LINES[0], LINES[0]], "d.csv"))
    with pytest.raises(CatalogError, match="Organizador desconhecido"):
        read_analytes_csv(_csv(tmp_path, ["OUTRO" + LINES[0][10:]], "e.csv"))


def test_carga_cria_preenche_e_e_idempotente(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _seed(conn)
    path = _csv(tmp_path)
    rows, w = read_analytes_csv(path)
    plan = plan_analytes_load(conn, rows, w, PENDING, {}, {})
    assert [p[0] for p in plan.providers_new] == ["THERMOFISHER"]
    assert list(plan.schemes_new) == [("THERMOFISHER", "Q1")]
    assert plan.unresolved == {("ECAT", "416"): "talvez = ECAT 1001"}
    assert plan.codes_fill == {
        ("ECAT", "406"): "E38",
        ("ECAT", "407"): "E38",
        ("INSA", "3Q"): "I42",
    }
    assert {r.edeia for r in plan.not_in_core} == {"101537", "900"}
    apply_analytes_load(conn, plan, file_name="a.csv", sha256="a" * 64, actor="JC")
    # E38 agrupa dois programas da ECAT
    assert conn.execute("SELECT count(*) FROM scheme WHERE code = 'E38'").fetchone() == (2,)
    n = conn.execute("SELECT count(*) FROM scheme_analyte").fetchone()
    assert n == (6,)  # 7 linhas − 1 por resolver
    again = plan_analytes_load(conn, *read_analytes_csv(path), PENDING, {}, {})
    assert again.empty


def test_codigo_interno_nao_se_partilha_entre_organizadores(
    conn: psycopg.Connection[Any],
) -> None:
    ids = _seed(conn)
    with pytest.raises(psycopg.errors.UniqueViolation, match="outro organizador"):
        conn.execute(
            "INSERT INTO scheme (provider_id, org_code, code, name) VALUES (%s, 'X', 'L2', 'x')",
            (ids["ECAT"],),
        )


def test_codigo_partilhado_declarado_e36(conn: psycopg.Connection[Any]) -> None:
    """E36 é partilhado por ECAT 502 e PNAEQ 1B (J. Coelho, 17/12/2026); o resto mantém a regra."""
    ids = _seed(conn)
    conn.execute(
        "INSERT INTO scheme (provider_id, org_code, code, name) VALUES (%s, '502', 'E36', 's2')",
        (ids["ECAT"],),
    )
    conn.execute(
        "INSERT INTO scheme (provider_id, org_code, code, name) VALUES (%s, '1B', 'e36', 's1')",
        (ids["INSA"],),
    )
    assert conn.execute("SELECT count(*) FROM scheme WHERE upper(code) = 'E36'").fetchone() == (2,)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM scheme_code_shared WHERE code = 'E36'")


def test_correspondencia_e_edeia_inactivo(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    """ECAT 416 = ECAT 1001 e "Screen 1" (ECAT 1B) = PNAEQ 1B (J. Coelho, 16/12/2026)."""
    ids = _seed(conn)
    conn.execute(
        "INSERT INTO scheme (provider_id, org_code, name) VALUES (%s, '1001', 'Homocysteine'), "
        "(%s, '1B', 'Coagulação')",
        (ids["ECAT"], ids["INSA"]),
    )
    lines = [
        LINES[6],  # ECAT 416 Homocisteína, E67
        "ECAT\tScreen 1\tL2\t1B\t1096\tFactor II\tHematologia\tAtivo",
        "INSA\tToxoplasmose\tI23\t6M\t2880\tToxoplasma IgG\tImunologia\tAtivo",
    ]
    rows, w = read_analytes_csv(_csv(tmp_path, lines))
    aliases = {("ECAT", "416"): ("ECAT", "1001"), ("ECAT", "1B"): ("INSA", "1B")}
    plan = plan_analytes_load(conn, rows, w, {}, aliases, {"2880": "inactivo"})
    assert plan.codes_fill[("ECAT", "1001")] == "E67"
    # L2 é da Labquality: não se preenche num programa do INSA
    assert ("INSA", "1B") not in plan.codes_fill
    assert any("L2 é de outro organizador" in x for x in plan.warnings)
    assert list(plan.schemes_new) == [("INSA", "6M")]
    apply_analytes_load(conn, plan, file_name="a.csv", sha256="a" * 64, actor="JC")
    got = conn.execute(
        "SELECT s.org_code, a.edeia_code, a.active FROM scheme_analyte a "
        "JOIN scheme s ON s.id = a.scheme_id ORDER BY 1"
    ).fetchall()
    assert got == [("1001", "555", True), ("1B", "1096", True), ("6M", "2880", False)]


def test_cobertura(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    from openpyxl import load_workbook

    from aeq.services.coverage import compute_coverage, coverage_xlsx

    _seed(conn)
    rows, w = read_analytes_csv(_csv(tmp_path, LINES[:6]))
    apply_analytes_load(
        conn, plan_analytes_load(conn, rows, w, {}, {}, {}), file_name="a", sha256="a" * 64,
        actor="JC",
    )  # fmt: skip
    crit = tmp_path / "criterios_desempenho_x.csv"
    crit.write_text(
        "Org,Cod Org,Cod Core,Criterio Falha,Inativo\n"
        'LABQUALITY,2200,L2,"VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0",'
        "False\nECAT,406,E38,Critérios qualitativos,False\n",
        encoding="utf-8",
    )
    eta = tmp_path / "eta.csv"
    eta.write_text(
        "N Testes,Sub Sigla,Nivel,Erro Total,Unidades Et\n300 - Colesterol, ,1,8.5,%\n",
        encoding="utf-8",
    )
    cov = compute_coverage(conn, criteria_path=crit, eta_path=eta)
    state = {r.edeia_code: r.state for r in cov.rows}
    assert state["300"] == "pronto" and state["301"] == "falta_eta"
    assert state["311"] == "motor_por_implementar"  # E38/406 qualitativo
    assert state["1096"] == "motor_por_implementar"  # E38/407: só pelo código interno
    assert state["101537"] == "sem_criterio"  # I42 não está na tabela
    assert state["900"] == "sem_criterio"  # Q1
    wb = load_workbook(__import__("io").BytesIO(coverage_xlsx(cov, generated_by="t")))
    assert wb.sheetnames == ["Por programa", "Analitos", "Notas"]
    assert str(wb["Por programa"]["E2"].value).startswith("=COUNTIFS(")
