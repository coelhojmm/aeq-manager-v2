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
    plan = plan_analytes_load(conn, rows, w, PENDING)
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
    again = plan_analytes_load(conn, *read_analytes_csv(path), PENDING)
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
