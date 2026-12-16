"""Gestão de equipamentos na aplicação: motivo obrigatório, histórico, fim de serviço,
eliminação lógica só sem resultados ligados."""

from __future__ import annotations

from datetime import date
from typing import Any

import psycopg
import pytest

from aeq.services.equipment_admin import (
    EquipmentError,
    create_instrument,
    delete_instrument,
    end_service,
    set_active,
    update_instrument,
)

NEW = {
    "internal_number": "crl-302",
    "model": "e801",
    "serial_number": "18U0-03",
    "service_start": "2024-03-20",
    "area": "Imunologia",
}


def test_criar_exige_motivo_e_regista_historico(conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(EquipmentError, match="motivo"):
        create_instrument(conn, NEW, actor="JC", reason="")
    iid = create_instrument(conn, NEW, actor="JC", reason="Equipamento novo da linha 3")
    row = conn.execute(
        "SELECT internal_number, serial_key, source, service_start FROM instrument WHERE id=%s",
        (iid,),
    ).fetchone()
    assert row == ("CRL-302", "18U003", "manual", date(2024, 3, 20))
    h = conn.execute(
        "SELECT field, changed_by, reason FROM instrument_history WHERE instrument_id=%s",
        (iid,),
    ).fetchall()
    assert h == [("*", "JC", "Equipamento novo da linha 3")]


def test_corrigir_numero_e_campos_fica_no_historico(conn: psycopg.Connection[Any]) -> None:
    iid = create_instrument(
        conn, {**NEW, "internal_number": "CRL-306"}, actor="JC", reason="carga inicial"
    )
    diffs = update_instrument(
        conn,
        iid,
        {"internal_number": "CRL-307", "notes": "linha 3"},
        actor="JC",
        reason="Nr. LAB correcto é o 307",
    )
    assert {d.field for d in diffs} == {"internal_number", "notes"}
    hist = conn.execute(
        "SELECT field, old_value, new_value FROM instrument_history "
        "WHERE instrument_id=%s AND field='internal_number'",
        (iid,),
    ).fetchone()
    assert hist == ("internal_number", "CRL-306", "CRL-307")
    with pytest.raises(EquipmentError, match="Sem alterações"):
        update_instrument(conn, iid, {"notes": "linha 3"}, actor="JC", reason="repetido")


def test_formato_e_datas_validados(conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(EquipmentError, match="CRL-123"):
        create_instrument(conn, {**NEW, "internal_number": "302"}, actor="JC", reason="teste x")
    iid = create_instrument(conn, NEW, actor="JC", reason="teste x")
    with pytest.raises(EquipmentError, match="anterior ao início"):
        end_service(conn, iid, date(2020, 1, 1), actor="JC", reason="substituído")


def test_fim_de_servico_e_desactivar(conn: psycopg.Connection[Any]) -> None:
    iid = create_instrument(conn, NEW, actor="JC", reason="teste x")
    end_service(conn, iid, date(2026, 1, 1), actor="JC", reason="substituído pelo novo")
    row = conn.execute("SELECT service_end, obsolete FROM instrument WHERE id=%s", (iid,))
    assert row.fetchone() == (date(2026, 1, 1), True)
    set_active(conn, iid, False, actor="JC", reason="saiu do laboratório")
    with pytest.raises(EquipmentError, match="Sem alterações"):
        set_active(conn, iid, False, actor="JC", reason="saiu do laboratório")


def test_eliminar_so_sem_resultados_e_logicamente(conn: psycopg.Connection[Any]) -> None:
    iid = create_instrument(conn, NEW, actor="JC", reason="teste x")
    delete_instrument(conn, iid, actor="JC", reason="criado por engano")
    row = conn.execute(
        "SELECT active, deleted_by, deleted_reason FROM instrument WHERE id=%s", (iid,)
    ).fetchone()
    assert row == (False, "JC", "criado por engano")  # continua na base
    with pytest.raises(EquipmentError, match="eliminado"):
        update_instrument(conn, iid, {"notes": "x"}, actor="JC", reason="teste x")


def test_eliminar_recusado_com_resultados_ligados(
    conn: psycopg.Connection[Any], seed: dict[str, int]
) -> None:
    iid = create_instrument(conn, NEW, actor="JC", reason="teste x")
    conn.execute(
        "INSERT INTO result_key (scheme_id, round_label, sample_label, analyte_code, "
        "instrument_id) VALUES (%s, '25/1', 'S001', 1, %s)",
        (seed["scheme"], iid),
    )
    with pytest.raises(EquipmentError, match="resultado"):
        delete_instrument(conn, iid, actor="JC", reason="criado por engano")
