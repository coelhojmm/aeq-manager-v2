"""Gestão de equipamentos na aplicação (página Equipamentos; só perfil admin).

Regras (16/12/2026):
  * Toda a escrita exige motivo (≥ 5 caracteres) e fica em instrument_history (imutável), com
    quem e quando.
  * "Apagar" um equipamento é desactivá-lo ou registar o fim de serviço. Só um registo criado
    por engano e SEM resultados de AEQ ligados pode ser ELIMINADO; mesmo assim é uma
    eliminação lógica (deleted_*), nunca física.
  * O Nr. LAB pode ser corrigido (ex.: CRL-306 → CRL-307); a chave (Nr. LAB, n.º de série
    normalizado) continua única.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import psycopg

from aeq.services.equipment import serial_key

# Campo → tipo ('text' | 'bool' | 'date'). Só estes campos são editáveis.
EDITABLE: dict[str, str] = {
    "internal_number": "text",
    "designation": "text",
    "area": "text",
    "line_name": "text",
    "brand": "text",
    "model": "text",
    "serial_number": "text",
    "asset_number": "text",
    "lcin_code": "text",
    "location_note": "text",
    "notes": "text",
    "robotics": "bool",
    "service_start": "date",
    "service_end": "date",
    "obsolete": "bool",
    "aeq_relevant": "bool",
}
_NR_RE = r"^[A-Z]+-[0-9]{3,}$"


class EquipmentError(ValueError):
    """Pedido inválido (o utilizador vê a mensagem)."""


@dataclass(frozen=True, slots=True)
class Change:
    field: str
    old: Any
    new: Any


def _reason(reason: str | None) -> str:
    r = (reason or "").strip()
    if len(r) < 5:
        raise EquipmentError("Indique o motivo (pelo menos 5 caracteres)")
    return r


def _norm(field: str, value: Any) -> Any:
    kind = EDITABLE.get(field)
    if kind is None:
        raise EquipmentError(f"Campo não editável: {field}")
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if kind == "bool":
        if not isinstance(value, bool):
            raise EquipmentError(f"{field}: valor lógico esperado")
        return value
    if kind == "date":
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value))
        except ValueError as exc:
            raise EquipmentError(f"{field}: data inválida ({value!r})") from exc
    text = " ".join(str(value).split())
    if field == "internal_number":
        import re

        text = text.upper().replace(" ", "")
        if not re.match(_NR_RE, text):
            raise EquipmentError("Nr. LAB no formato CRL-123")
    return text


def _txt(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    return v.isoformat() if isinstance(v, date) else str(v)


def _history(
    conn: psycopg.Connection[Any],
    iid: int,
    field: str,
    old: Any,
    new: Any,
    actor: str,
    reason: str,
) -> None:
    conn.execute(
        "INSERT INTO aeq.instrument_history (instrument_id, field, old_value, new_value, "
        "changed_by, reason) VALUES (%s, %s, %s, %s, %s, %s)",
        (iid, field, _txt(old), _txt(new), actor, reason),
    )


def _get(conn: psycopg.Connection[Any], iid: int) -> dict[str, Any]:
    cols = ", ".join(EDITABLE)
    row = conn.execute(
        f"SELECT {cols}, active, deleted_at FROM aeq.instrument WHERE id = %s FOR UPDATE",
        (iid,),
    ).fetchone()
    if row is None:
        raise EquipmentError("Equipamento não encontrado")
    out = dict(zip([*EDITABLE, "active", "deleted_at"], row, strict=True))
    if out["deleted_at"] is not None:
        raise EquipmentError("Equipamento eliminado: não pode ser alterado")
    return out


def _check(rec: dict[str, Any]) -> None:
    if not rec.get("internal_number") or not rec.get("model"):
        raise EquipmentError("Nr. LAB e modelo são obrigatórios")
    s, e = rec.get("service_start"), rec.get("service_end")
    if s and e and e < s:
        raise EquipmentError("Fim de serviço anterior ao início")


def create_instrument(
    conn: psycopg.Connection[Any], data: dict[str, Any], *, actor: str, reason: str
) -> int:
    why = _reason(reason)
    rec = {f: _norm(f, v) for f, v in data.items()}
    _check(rec)
    rec["serial_key"] = serial_key(rec.get("serial_number"))
    cols = list(rec)
    with conn.transaction():
        try:
            row = conn.execute(
                f"INSERT INTO aeq.instrument ({', '.join(cols)}, source) "
                f"VALUES ({', '.join(['%s'] * len(cols))}, 'manual') RETURNING id",
                [rec[c] for c in cols],
            ).fetchone()
        except psycopg.errors.UniqueViolation as exc:
            raise EquipmentError(
                "Já existe um equipamento com este Nr. LAB e n.º de série"
            ) from exc
        assert row is not None
        iid = int(row[0])
        _history(conn, iid, "*", None, "criado na aplicação", actor, why)
    return iid


def update_instrument(
    conn: psycopg.Connection[Any],
    iid: int,
    changes: dict[str, Any],
    *,
    actor: str,
    reason: str,
) -> list[Change]:
    why = _reason(reason)
    with conn.transaction():
        cur = _get(conn, iid)
        new = {f: _norm(f, v) for f, v in changes.items()}
        diffs = [Change(f, cur[f], v) for f, v in new.items() if _txt(cur[f]) != _txt(v)]
        if not diffs:
            raise EquipmentError("Sem alterações")
        merged = {**cur, **new}
        _check(merged)
        sets = [f"{c.field} = %s" for c in diffs]
        params = [c.new for c in diffs]
        if any(c.field == "serial_number" for c in diffs):
            sets.append("serial_key = %s")
            params.append(serial_key(merged.get("serial_number")))
        try:
            conn.execute(
                f"UPDATE aeq.instrument SET {', '.join(sets)}, updated_at = now() WHERE id = %s",
                [*params, iid],
            )
        except psycopg.errors.UniqueViolation as exc:
            raise EquipmentError(
                "Já existe um equipamento com este Nr. LAB e n.º de série"
            ) from exc
        for c in diffs:
            _history(conn, iid, c.field, c.old, c.new, actor, why)
    return diffs


def end_service(
    conn: psycopg.Connection[Any], iid: int, end: date, *, actor: str, reason: str
) -> list[Change]:
    """Fim de serviço: data de fim + obsoleto (o equipamento fica no histórico)."""
    return update_instrument(
        conn, iid, {"service_end": end, "obsolete": True}, actor=actor, reason=reason
    )


def set_active(
    conn: psycopg.Connection[Any], iid: int, active: bool, *, actor: str, reason: str
) -> None:
    why = _reason(reason)
    with conn.transaction():
        cur = _get(conn, iid)
        if cur["active"] == active:
            raise EquipmentError("Sem alterações")
        conn.execute(
            "UPDATE aeq.instrument SET active = %s, updated_at = now() WHERE id = %s",
            (active, iid),
        )
        _history(conn, iid, "active", cur["active"], active, actor, why)


def delete_instrument(conn: psycopg.Connection[Any], iid: int, *, actor: str, reason: str) -> None:
    """Eliminação lógica de um registo criado por engano, sem resultados de AEQ ligados."""
    why = _reason(reason)
    with conn.transaction():
        _get(conn, iid)
        linked = conn.execute(
            "SELECT count(*) FROM aeq.result_key WHERE instrument_id = %s", (iid,)
        ).fetchone()
        if linked and linked[0]:
            raise EquipmentError(
                f"Tem {linked[0]} resultado(s) de AEQ ligados: não pode ser eliminado. "
                "Registe o fim de serviço ou desactive-o."
            )
        conn.execute(
            "UPDATE aeq.instrument SET active = false, deleted_at = now(), deleted_by = %s, "
            "deleted_reason = %s, updated_at = now() WHERE id = %s",
            (actor, why, iid),
        )
        _history(conn, iid, "eliminado", None, "eliminado (registo criado por engano)", actor, why)
