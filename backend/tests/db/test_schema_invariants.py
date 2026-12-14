"""A base de dados defende os invariantes por si, mesmo contra SQL manual."""

from __future__ import annotations

from typing import Any

import psycopg
import pytest
from psycopg import errors

Conn = psycopg.Connection[Any]


def add_version(
    conn: Conn,
    seed: dict[str, int],
    *,
    version_no: int,
    value: str = "5.30",
    decimals: int = 2,
    current: bool = True,
    key: str = "key",
) -> int:
    row = conn.execute(
        "INSERT INTO result_version (result_key_id, version_no, raw_result_id, status, value_kind, "
        "operator, value_numeric, value_decimals, unit, target_numeric, target_decimals, "
        "is_current, created_by) VALUES (%s, %s, %s, 'submetida', 'quantitativo', '=', %s, %s, "
        "'mmol/L', 5.00, 2, %s, 'teste') RETURNING id",
        (seed[key], version_no, seed["raw"], value, decimals, current),
    ).fetchone()
    assert row is not None
    return int(row[0])


# Só contam recusas por integridade ou pelos triggers de protecção — não erros de sintaxe/FK.
REFUSALS = (errors.CheckViolation, errors.UniqueViolation, errors.InsufficientPrivilege)


def expect_refused(conn: Conn, sql: str, params: tuple[Any, ...] = ()) -> None:
    with pytest.raises(REFUSALS), conn.transaction():
        conn.execute(sql, params)


# --- I6: RAW e auditoria imutáveis ---------------------------------------------------------


def test_raw_nao_pode_ser_alterado_nem_apagado(conn: Conn, seed: dict[str, int]) -> None:
    expect_refused(
        conn, "UPDATE raw_result SET result_literal = '9,99' WHERE id = %s", (seed["raw"],)
    )
    expect_refused(conn, "DELETE FROM raw_result WHERE id = %s", (seed["raw"],))
    lit = conn.execute(
        "SELECT result_literal FROM raw_result WHERE id=%s", (seed["raw"],)
    ).fetchone()
    assert lit == ("5,30",)


def test_auditoria_append_only(conn: Conn) -> None:
    conn.execute(
        "INSERT INTO audit_log (actor, action, entity, entity_id) VALUES ('t','criar','x','1')"
    )
    expect_refused(conn, "UPDATE audit_log SET actor = 'outro'")
    expect_refused(conn, "DELETE FROM audit_log")


# --- Versões: uma vigente, valores imutáveis ----------------------------------------------


def test_duas_versoes_vigentes_recusadas(conn: Conn, seed: dict[str, int]) -> None:
    add_version(conn, seed, version_no=1)
    with pytest.raises(errors.UniqueViolation), conn.transaction():
        add_version(conn, seed, version_no=2)


def test_valor_de_versao_e_imutavel(conn: Conn, seed: dict[str, int]) -> None:
    v1 = add_version(conn, seed, version_no=1)
    expect_refused(conn, "UPDATE result_version SET value_numeric = 9.99 WHERE id = %s", (v1,))
    expect_refused(conn, "DELETE FROM result_version WHERE id = %s", (v1,))


def test_correccao_cria_nova_versao_e_evento(conn: Conn, seed: dict[str, int]) -> None:
    v1 = add_version(conn, seed, version_no=1)
    conn.execute("UPDATE result_version SET is_current = false WHERE id = %s", (v1,))
    v2 = add_version(conn, seed, version_no=2, value="5.31")
    conn.execute(
        "INSERT INTO correction_event (from_version_id, to_version_id, kind, reason, author) "
        "VALUES (%s, %s, 'revisao_humana', 'Erro de transcrição confirmado no PDF', 'revisor')",
        (v1, v2),
    )
    # a versão retirada não pode voltar a ser vigente às escondidas
    expect_refused(conn, "UPDATE result_version SET is_current = true WHERE id = %s", (v1,))
    # o evento de correcção é imutável e exige motivo
    expect_refused(conn, "UPDATE correction_event SET reason = 'xxxxx'")
    old = conn.execute("SELECT value_numeric FROM result_version WHERE id=%s", (v1,)).fetchone()
    assert old is not None and str(old[0]) == "5.30"  # histórico preservado


def test_correccao_sem_motivo_recusada(conn: Conn, seed: dict[str, int]) -> None:
    v1 = add_version(conn, seed, version_no=1, current=False)
    v2 = add_version(conn, seed, version_no=2)
    expect_refused(
        conn,
        "INSERT INTO correction_event (from_version_id, to_version_id, kind, reason, author) "
        "VALUES (%s, %s, 'revisao_humana', '  ', 'revisor')",
        (v1, v2),
    )


# --- Modelo de valor na base (I5, I7) ------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "op", "num", "dec", "qual"),
    [
        ("quantitativo", None, "5.30", 2, None),  # sem operador
        ("quantitativo", "=", "5.30", 1, None),  # casas decimais incoerentes
        ("ausente", None, "0", 0, None),  # ausente com número (seria "zero inventado")
        ("qualitativo", "=", None, None, "POS"),  # qualitativo com operador
        ("quantitativo", "~", "5.3", 1, None),  # operador inválido
    ],
)
def test_modelo_de_valor_incoerente_recusado(
    conn: Conn,
    seed: dict[str, int],
    kind: str,
    op: str | None,
    num: str | None,
    dec: int | None,
    qual: str | None,
) -> None:
    expect_refused(
        conn,
        "INSERT INTO result_version (result_key_id, version_no, raw_result_id, status, value_kind, "
        "operator, value_numeric, value_decimals, qualitative, created_by) "
        "VALUES (%s, 1, %s, 'submetida', %s, %s, %s, %s, %s, 'teste')",
        (seed["key"], seed["raw"], kind, op, num, dec, qual),
    )


def test_zeros_finais_preservados(conn: Conn, seed: dict[str, int]) -> None:
    v = add_version(conn, seed, version_no=1, value="5.30", decimals=2)
    row = conn.execute(
        "SELECT value_numeric::text FROM result_version WHERE id=%s", (v,)
    ).fetchone()
    assert row == ("5.30",)


# --- I9: grão das vistas de reporting -----------------------------------------------------


def test_grao_das_vistas_com_reavaliacoes(conn: Conn, seed: dict[str, int]) -> None:
    # 3 versões do mesmo resultado (só a última vigente)
    for n in (1, 2):
        add_version(conn, seed, version_no=n, current=False)
    v3 = add_version(conn, seed, version_no=3)
    # 2 reavaliações do mesmo critério/métrica (só uma vigente) + outra métrica
    for current in (False, False, True):
        conn.execute(
            "INSERT INTO evaluation (result_version_id, criterion_source, metric, "
            "reported_numeric, outcome, rule_version, is_current) "
            "VALUES (%s, 'organizador', 'z', -1.2, 'aceitavel', '1', %s)",
            (v3, current),
        )
    conn.execute(
        "INSERT INTO evaluation (result_version_id, criterion_source, metric, recomputed_numeric, "
        "outcome, rule_version) VALUES (%s, 'interno', 'S', -0.6, 'aceitavel', '1')",
        (v3,),
    )
    rows, keys = conn.execute(
        "SELECT count(*), count(DISTINCT result_key_id) FROM v_result_current"
    ).fetchone()  # type: ignore[misc]
    assert rows == keys == 1
    rows, keys = conn.execute(
        "SELECT count(*), count(DISTINCT (result_key_id, criterion_source, metric)) "
        "FROM v_evaluation_current"
    ).fetchone()  # type: ignore[misc]
    assert rows == keys == 2


def test_duas_avaliacoes_vigentes_recusadas(conn: Conn, seed: dict[str, int]) -> None:
    v = add_version(conn, seed, version_no=1)
    sql = (
        "INSERT INTO evaluation (result_version_id, criterion_source, metric, outcome, "
        "rule_version) VALUES (%s, 'organizador', 'z', 'aceitavel', '1')"
    )
    conn.execute(sql, (v,))
    expect_refused(conn, sql, (v,))


def test_sinal_negativo_preservado(conn: Conn, seed: dict[str, int]) -> None:
    v = add_version(conn, seed, version_no=1)
    conn.execute(
        "INSERT INTO evaluation (result_version_id, criterion_source, metric, reported_numeric, "
        "outcome, rule_version) VALUES (%s, 'organizador', 'D%%', -5.3, 'aceitavel', '1')",
        (v,),
    )
    row = conn.execute("SELECT reported_numeric::text FROM v_evaluation_current").fetchone()
    assert row == ("-5.3",)


# --- I4: beta-hCG 185 vs 3784 --------------------------------------------------------------


def test_mapeamento_185_3784_nao_pode_ser_trocado(conn: Conn, seed: dict[str, int]) -> None:
    mid = conn.execute(
        "INSERT INTO analyte_mapping (scheme_id, provider_name, analyte_code) "
        "VALUES (%s, 'hCG', 185) RETURNING id",
        (seed["scheme"],),
    ).fetchone()[0]  # type: ignore[index]
    expect_refused(conn, "UPDATE analyte_mapping SET analyte_code = 3784 WHERE id = %s", (mid,))
    pair = conn.execute("SELECT code_a, code_b FROM protected_analyte_pair").fetchall()
    assert (185, 3784) in pair


# --- Documentos e casos --------------------------------------------------------------------


def test_documento_duplicado_binario_recusado(conn: Conn, seed: dict[str, int]) -> None:
    expect_refused(
        conn,
        "INSERT INTO document (sha256, original_name, storage_uri, source) "
        "VALUES (%s, 'copia.pdf', 'mem://copia.pdf', 'email')",
        ("a" * 64,),
    )


def test_caso_fechado_exige_categoria(conn: Conn) -> None:
    expect_refused(
        conn,
        "INSERT INTO investigation_case (opened_by, status, closed_at, closed_by) "
        "VALUES ('t', 'fechado', now(), 't')",
    )
