"""Gestão do catálogo AEQ na aplicação (página «Programas AEQ»; só perfil admin).

Mesmas regras da página Equipamentos (16/12/2026):
  * toda a escrita exige motivo (≥ 5 caracteres) e fica em scheme_history (imutável);
  * "apagar" um programa = desactivá-lo (deixa de ser usado); nunca se elimina, porque pode
    ter rondas e resultados ligados;
  * o código interno do laboratório é único em todo o catálogo; o código do organizador é
    único dentro do organizador.
"""

from __future__ import annotations

import re
from typing import Any

import psycopg

# Campo → tipo. Só estes campos são editáveis na página.
EDITABLE: dict[str, str] = {
    "code": "code",
    "org_code": "text",
    "org_code_by_lab": "bool",
    "distributor_code": "text",
    "name": "text",
    "name_pt": "text",
    "name_short": "text",
    "language": "lang",
    "group_name": "text",
    "area": "text",
    "rounds_per_year": "rounds",
    "rounds_text": "text",
    "samples_text": "text",
    "parameters_text": "text",
    "examinations_en": "text",
    "accreditation": "accr",
    "accreditation_text": "text",
    "results_per_set": "posint",
    "eqa3": "bool",
    "poct": "bool",
    "notes": "text",
    "responsible": "text",
    "website": "text",
    "legend_mark": "text",
    "centre_note": "text",
}
ENROLMENT_STATUS = ("inscrito", "a_confirmar", "nao_inscrito")
_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9._-]{0,15}$")


class SchemeError(ValueError):
    """Pedido inválido (o utilizador vê a mensagem)."""


def _reason(reason: str | None) -> str:
    r = (reason or "").strip()
    if len(r) < 5:
        raise SchemeError("Indique o motivo (pelo menos 5 caracteres)")
    return r


def _norm(f: str, value: Any) -> Any:
    kind = EDITABLE.get(f)
    if kind is None:
        raise SchemeError(f"Campo não editável: {f}")
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if kind == "bool":
        if not isinstance(value, bool):
            raise SchemeError(f"{f}: valor lógico esperado")
        return value
    if kind in ("rounds", "posint"):
        try:
            n = int(value)
        except (TypeError, ValueError) as exc:
            raise SchemeError(f"{f}: número inteiro esperado") from exc
        if n < 1 or (kind == "rounds" and n > 52):
            raise SchemeError(f"{f}: valor fora do intervalo")
        return n
    text = " ".join(str(value).split())
    if kind == "code":
        text = text.upper().replace(" ", "")
        if not _CODE_RE.match(text):
            raise SchemeError("Código interno inválido (ex.: L2, N3, R1, E14)")
    elif kind == "lang":
        text = text.lower()
        if not re.match(r"^[a-z]{2}$", text):
            raise SchemeError("Língua: código de 2 letras (ex.: en, pt)")
    elif kind == "accr" and text not in ("sim", "parcial", "nao"):
        raise SchemeError("Acreditação: sim, parcial ou nao")
    return text


def _txt(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _history(
    conn: psycopg.Connection[Any],
    sid: int,
    f: str,
    old: Any,
    new: Any,
    actor: str,
    reason: str,
) -> None:
    conn.execute(
        "INSERT INTO aeq.scheme_history (scheme_id, field, old_value, new_value, changed_by, "
        "reason) VALUES (%s, %s, %s, %s, %s, %s)",
        (sid, f, _txt(old), _txt(new), actor, reason),
    )


def _get(conn: psycopg.Connection[Any], sid: int) -> dict[str, Any]:
    cols = ", ".join(EDITABLE)
    row = conn.execute(
        f"SELECT {cols}, active FROM aeq.scheme WHERE id = %s FOR UPDATE", (sid,)
    ).fetchone()
    if row is None:
        raise SchemeError("Programa não encontrado")
    return dict(zip([*EDITABLE, "active"], row, strict=True))


def _check(rec: dict[str, Any]) -> None:
    if not rec.get("name"):
        raise SchemeError("O nome do programa é obrigatório")
    if not rec.get("org_code") and not rec.get("code"):
        raise SchemeError("Indique o código do organizador ou o código interno")


def _unique_violation(exc: psycopg.errors.UniqueViolation) -> SchemeError:
    msg = str(exc)
    if "scheme_code_other_provider" in msg or "já usado por outro organizador" in msg:
        return SchemeError("Esse código interno já é usado por outro organizador")
    if "scheme_org_code" in msg:
        return SchemeError("Já existe um programa deste organizador com esse código")
    return SchemeError("Programa duplicado")


def create_scheme(
    conn: psycopg.Connection[Any],
    provider_id: int,
    data: dict[str, Any],
    *,
    actor: str,
    reason: str,
) -> int:
    why = _reason(reason)
    rec = {f: _norm(f, v) for f, v in data.items()}
    _check(rec)
    if conn.execute("SELECT 1 FROM aeq.provider WHERE id = %s", (provider_id,)).fetchone() is None:
        raise SchemeError("Organizador não encontrado")
    for flag in ("org_code_by_lab",):
        rec[flag] = bool(rec.get(flag))
    cols = list(rec)
    with conn.transaction():
        try:
            row = conn.execute(
                f"INSERT INTO aeq.scheme (provider_id, {', '.join(cols)}, source) "
                f"VALUES (%s, {', '.join(['%s'] * len(cols))}, 'manual') RETURNING id",
                [provider_id, *(rec[c] for c in cols)],
            ).fetchone()
        except psycopg.errors.UniqueViolation as exc:
            raise _unique_violation(exc) from exc
        assert row is not None
        sid = int(row[0])
        _history(conn, sid, "*", None, "criado na aplicação", actor, why)
    return sid


def update_scheme(
    conn: psycopg.Connection[Any],
    sid: int,
    changes: dict[str, Any],
    *,
    actor: str,
    reason: str,
) -> list[str]:
    why = _reason(reason)
    with conn.transaction():
        cur = _get(conn, sid)
        new = {f: _norm(f, v) for f, v in changes.items()}
        if new.get("org_code_by_lab") is None and "org_code_by_lab" in new:
            new["org_code_by_lab"] = False
        diffs = [(f, cur[f], v) for f, v in new.items() if _txt(cur[f]) != _txt(v)]
        if not diffs:
            raise SchemeError("Sem alterações")
        _check({**cur, **new})
        try:
            conn.execute(
                f"UPDATE aeq.scheme SET {', '.join(f'{f} = %s' for f, _, _ in diffs)}, "
                "updated_at = now() WHERE id = %s",
                [*(v for _, _, v in diffs), sid],
            )
        except psycopg.errors.UniqueViolation as exc:
            raise _unique_violation(exc) from exc
        for f, old, v in diffs:
            _history(conn, sid, f, old, v, actor, why)
    return [f for f, _, _ in diffs]


def set_active(
    conn: psycopg.Connection[Any], sid: int, active: bool, *, actor: str, reason: str
) -> None:
    why = _reason(reason)
    with conn.transaction():
        cur = _get(conn, sid)
        if cur["active"] == active:
            raise SchemeError("Sem alterações")
        conn.execute(
            "UPDATE aeq.scheme SET active = %s, updated_at = now() WHERE id = %s", (active, sid)
        )
        _history(conn, sid, "active", cur["active"], active, actor, why)


def set_enrolment(
    conn: psycopg.Connection[Any],
    sid: int,
    year: int,
    status: str,
    rounds_planned: int | None,
    notes: str | None,
    *,
    actor: str,
    reason: str,
) -> None:
    why = _reason(reason)
    if status not in ENROLMENT_STATUS:
        raise SchemeError("Estado da inscrição: inscrito, a_confirmar ou nao_inscrito")
    if not 2000 <= year <= 2100:
        raise SchemeError("Ano inválido")
    if rounds_planned is not None and not 1 <= rounds_planned <= 52:
        raise SchemeError("Ensaios previstos fora de 1–52")
    note = " ".join((notes or "").split()) or None
    with conn.transaction():
        _get(conn, sid)
        old = conn.execute(
            "SELECT status, rounds_planned, notes FROM aeq.scheme_enrolment "
            "WHERE scheme_id = %s AND year = %s FOR UPDATE",
            (sid, year),
        ).fetchone()
        if old is not None and (old[0], old[1], old[2]) == (status, rounds_planned, note):
            raise SchemeError("Sem alterações")
        conn.execute(
            "INSERT INTO aeq.scheme_enrolment (scheme_id, year, status, rounds_planned, notes) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (scheme_id, year) DO UPDATE SET "
            "status = EXCLUDED.status, rounds_planned = EXCLUDED.rounds_planned, "
            "notes = EXCLUDED.notes, updated_at = now()",
            (sid, year, status, rounds_planned, note),
        )
        old_txt = None if old is None else f"{old[0]} ({old[1] or '?'}/ano)"
        _history(
            conn,
            sid,
            f"inscricao:{year}",
            old_txt,
            f"{status} ({rounds_planned or '?'}/ano)",
            actor,
            why,
        )
