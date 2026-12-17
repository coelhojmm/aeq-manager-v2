"""Equipamento indicado no relatório → equipamento do registo (pelo número de série)."""

from __future__ import annotations

from typing import Any

import psycopg

from aeq.services.importer import resolve_instrument


def _add(conn: psycopg.Connection[Any], nr: str, serial: str, key: str) -> int:
    row = conn.execute(
        "INSERT INTO instrument (internal_number, model, serial_number, serial_key) "
        "VALUES (%s, 'XR-10', %s, %s) RETURNING id",
        (nr, serial, key),
    ).fetchone()
    assert row is not None
    return int(row[0])


def test_resolve_pelo_numero_de_serie(conn: psycopg.Connection[Any]) -> None:
    xr1 = _add(conn, "CRL-511", "13034", "13034")
    assert resolve_instrument(conn, "XR1 - 13034") == xr1
    assert resolve_instrument(conn, "XR1 -13034 ") == xr1


def test_sem_serie_ou_ambiguo_fica_sem_equipamento(conn: psycopg.Connection[Any]) -> None:
    _add(conn, "CRL-600", "777", "777")
    _add(conn, "CRL-601", "0777", "777")  # mesma série normalizada → ambíguo
    assert resolve_instrument(conn, "cobas e801") is None
    assert resolve_instrument(conn, "e602") is None
    assert resolve_instrument(conn, "XR9 - 777") is None
    assert resolve_instrument(conn, "XR9 - 99999") is None
    assert resolve_instrument(conn, None) is None
