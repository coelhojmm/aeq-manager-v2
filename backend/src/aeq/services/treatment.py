"""Tratamento de falhas: lista única de trabalho e cronologia (27/12/2026).

* ``work_items`` junta, por resultado, o estado, os comentários vigentes, o caso e o que
  aconteceu nas rondas seguintes. Serve a lista «Tratamento» e o histórico do analito.
* ``timeline`` junta numa só sequência os comentários, as notas do caso, as decisões finais e
  as alterações do caso, sempre com autor e data.

Só leitura: quem escreve é ``services/records.py``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import psycopg
from psycopg.rows import dict_row

from aeq.domain.treatment import WAITING_STATUS
from aeq.services.hypotheses import round_key
from aeq.services.records import closure_problems

FINAL_LABEL = {"aceitavel": "aceitável", "falha": "falha", "nao_avaliavel": "não avaliável"}
KIND_LABEL = {
    "correctiva": "correctiva",
    "preventiva": "preventiva",
    "imediata": "imediata",
    "verificacao": "de verificação",
}
FIELD_LABEL = {
    "category": "Categoria",
    "subcategory": "Subcategoria",
    "root_cause": "Causa provável",
    "patient_impact": "Impacto nos doentes",
    "owner": "Responsável",
    "due_date": "Prazo",
}


def _dicts(conn: psycopg.Connection[Any], sql: str, params: Sequence[Any]) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# ---------------------------------------------------------------------------------------------
# Cronologia
# ---------------------------------------------------------------------------------------------
def _chains(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Agrupa as versões de cada texto, da original para a vigente."""
    follower = {r["supersedes_id"]: r for r in rows if r["supersedes_id"] is not None}
    out = []
    for r in rows:
        if r["supersedes_id"] is not None:
            continue
        chain = [r]
        while chain[-1]["id"] in follower:
            chain.append(follower[chain[-1]["id"]])
        out.append(chain)
    return out


def _text_event(kind: str, chain: list[dict[str, Any]]) -> dict[str, Any]:
    first, last = chain[0], chain[-1]
    edited = len(chain) > 1
    return {
        "tipo": kind,
        "id": last["id"],
        "texto": last["text"],
        "data_facto": last["event_date"],
        "autor": first["author"],
        "em": first["created_at"],
        "editado_por": last["author"] if edited else None,
        "editado_em": last["created_at"] if edited else None,
        "versoes": [
            {
                "texto": v["text"],
                "autor": v["author"],
                "em": v["created_at"],
                "data_facto": v["event_date"],
            }
            for v in chain[:-1]
        ],
    }


def _case_event_text(
    action: str, details: Mapping[str, Any], act: Mapping[str, Any] | None
) -> str | None:
    what = f"{KIND_LABEL.get(act['kind'], act['kind'])}: {act['description']}" if act else ""
    if action == "abrir_caso":
        cat = details.get("category")
        return "Tratamento iniciado" + (f" · Categoria: {cat}" if cat else "")
    if action == "actualizar_caso":
        parts = [
            f"{label}: {details[k] or '(retirado)'}"
            for k, label in FIELD_LABEL.items()
            if k in details
        ]
        status = details.get("status")
        if status == WAITING_STATUS:
            parts.append("Fica a aguardar a próxima ronda")
        elif status and not details.get("motivo"):
            parts.append("Em tratamento")
        return " · ".join(parts) or None
    if action == "definir_accao":
        owner = f" (responsável: {act['owner']})" if act else ""
        return f"Acção {what}{owner}"
    if action == "concluir_accao":
        return f"Acção concluída, {what}"
    if action == "verificar_eficacia":
        return f"Acção {'eficaz' if details.get('effective') else 'não eficaz'}, {what}"
    if action == "fechar_caso":
        return "Tratamento concluído"
    return None


def timeline(
    conn: psycopg.Connection[Any],
    *,
    result_key_id: int | None = None,
    case_id: int | None = None,
) -> list[dict[str, Any]]:
    """Sequência do mais antigo para o mais recente. A data é a do facto, se foi indicada.

    Para um resultado inclui os seus casos e os comentários dos outros resultados tratados no
    mesmo caso (identificados por amostra e equipamento).
    """
    case_ids = (
        [case_id]
        if case_id is not None
        else [
            r["case_id"]
            for r in _dicts(
                conn, "SELECT case_id FROM case_result WHERE result_key_id = %s", (result_key_id,)
            )
        ]
    )
    comments = _dicts(
        conn,
        "SELECT c.id, c.result_key_id, c.text, c.author, c.created_at, c.supersedes_id, "
        "c.event_date, k.round_label, k.sample_label, i.internal_number AS instrument "
        "FROM result_comment c JOIN result_key k ON k.id = c.result_key_id "
        "LEFT JOIN instrument i ON i.id = k.instrument_id "
        "WHERE c.result_key_id = %s OR c.result_key_id IN "
        "(SELECT result_key_id FROM case_result WHERE case_id = ANY(%s)) ORDER BY c.id",
        (result_key_id, case_ids),
    )
    notes = _dicts(
        conn,
        "SELECT n.id, n.case_id, n.text, n.author, n.created_at, n.supersedes_id, n.event_date, "
        "ic.status <> 'fechado' AS case_open "
        "FROM case_note n JOIN investigation_case ic ON ic.id = n.case_id "
        "WHERE n.case_id = ANY(%s) ORDER BY n.id",
        (case_ids,),
    )
    events: list[dict[str, Any]] = []
    for chain in _chains(comments):
        last = chain[-1]
        ev = _text_event("comentario", chain)
        ev["editavel"] = True
        ev["result_key_id"] = last["result_key_id"]
        if last["result_key_id"] != result_key_id:
            ev["resultado"] = " ".join(
                x for x in (last["round_label"], last["sample_label"], last["instrument"]) if x
            )
        events.append(ev)
    for chain in _chains(notes):
        ev = _text_event("nota", chain)
        # Um caso fechado está congelado na base: as suas notas já não se editam.
        ev["editavel"] = chain[-1]["case_open"]
        ev["caso_id"] = chain[-1]["case_id"]
        events.append(ev)
    if result_key_id is not None:
        for d in _dicts(
            conn,
            "SELECT tr.id, tr.final_outcome, tr.justification, tr.reviewer, tr.created_at "
            "FROM technical_review tr JOIN decision d ON d.id = tr.decision_id "
            "JOIN result_version rv ON rv.id = d.result_version_id WHERE rv.result_key_id = %s",
            (result_key_id,),
        ):
            label = FINAL_LABEL[d["final_outcome"]]
            events.append(
                {
                    "tipo": "decisao_final",
                    "id": d["id"],
                    "texto": f"Decisão final: {label}. {d['justification']}",
                    "autor": d["reviewer"],
                    "em": d["created_at"],
                }
            )
    ids = [str(c) for c in case_ids]
    actions = {
        a["id"]: a
        for a in _dicts(conn, "SELECT * FROM case_action WHERE case_id = ANY(%s)", (case_ids,))
    }
    for a in _dicts(
        conn,
        "SELECT id, at, actor, action, entity, entity_id, details FROM audit_log "
        "WHERE (entity = 'investigation_case' AND entity_id = ANY(%s)) "
        "OR (entity = 'case_action' AND details->>'case_id' = ANY(%s)) ORDER BY id",
        (ids, ids),
    ):
        is_action = a["entity"] == "case_action"
        text = _case_event_text(
            a["action"], a["details"], actions.get(int(a["entity_id"])) if is_action else None
        )
        if text is None:
            continue
        events.append(
            {
                "tipo": "caso",
                "id": a["id"],
                "texto": text,
                "autor": a["actor"],
                "em": a["at"],
                "caso_id": int(a["details"]["case_id"] if is_action else a["entity_id"]),
            }
        )
    # Ordenação estável: dia do facto, depois instante do registo.
    events.sort(key=lambda e: (e.get("data_facto") or e["em"].date(), e["em"]))
    return events


# ---------------------------------------------------------------------------------------------
# Lista de trabalho
# ---------------------------------------------------------------------------------------------
def _effective(row: Mapping[str, Any]) -> str:
    return str(row.get("final_outcome") or row["outcome"])


def _is_bad(row: Mapping[str, Any]) -> bool:
    return _effective(row) in ("falha", "avaliacao_tecnica")


def next_rounds(conn: psycopg.Connection[Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Desempenho dos mesmos analitos, no mesmo programa, nas rondas posteriores à falha.

    ``rows`` são os resultados do caso. Contam-se todos os equipamentos. A app não sabe se a
    amostra foi processada depois da acção correctiva: isso confirma-o quem conclui.
    """
    base = [r for r in rows if _is_bad(r)] or rows
    if not base:
        return []
    last: dict[tuple[str, int], str] = {}
    for r in base:
        key = (r["scheme_code"], r["analyte_code"])
        if key not in last or round_key(r["round_label"]) > round_key(last[key]):
            last[key] = r["round_label"]
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for (scheme, analyte), label in last.items():
        for r in _dicts(
            conn,
            "SELECT d.round_label, coalesce(tr.final_outcome, d.outcome) AS outcome, count(*) AS n "
            "FROM v_decision_current d JOIN scheme s ON s.id = d.scheme_id "
            "LEFT JOIN v_technical_review_current tr ON tr.decision_id = d.decision_id "
            "WHERE s.code = %s AND d.analyte_code = %s GROUP BY 1, 2",
            (scheme, analyte),
        ):
            if round_key(r["round_label"]) <= round_key(label):
                continue
            e = out.setdefault(
                (scheme, r["round_label"]),
                {
                    "programa": scheme,
                    "ronda": r["round_label"],
                    "resultados": 0,
                    "aceitaveis": 0,
                    "falhas": 0,
                },
            )
            e["resultados"] += r["n"]
            e["aceitaveis"] += r["n"] if r["outcome"] == "aceitavel" else 0
            e["falhas"] += r["n"] if r["outcome"] == "falha" else 0
    return [out[k] for k in sorted(out, key=lambda k: (round_key(k[1]), k[0]))]


def work_items(conn: psycopg.Connection[Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """``rows``: resultados com estado de tratamento, comentários ou casos (formato da API).

    Devolve os resultados com os comentários vigentes e, à parte, os casos (um caso pode juntar
    vários resultados, e um caso administrativo pode não ter nenhum).
    """
    by_id = {int(r["result_key_id"]): r for r in rows}
    comments: dict[int, list[dict[str, Any]]] = {}
    for c in _dicts(
        conn,
        "SELECT * FROM result_comment WHERE result_key_id = ANY(%s) ORDER BY id",
        (list(by_id),),
    ):
        comments.setdefault(c["result_key_id"], []).append(c)
    reviews = {
        r["result_key_id"]: r["justification"]
        for r in _dicts(
            conn,
            "SELECT d.result_key_id, tr.justification FROM v_technical_review_current tr "
            "JOIN v_decision_current d ON d.decision_id = tr.decision_id "
            "WHERE d.result_key_id = ANY(%s)",
            (list(by_id),),
        )
    }
    for rk, r in by_id.items():
        r["comentarios"] = [_text_event("comentario", ch) for ch in _chains(comments.get(rk, []))]
        r["decisao_final_justificacao"] = reviews.get(rk)

    cases = _dicts(
        conn,
        "SELECT ic.*, s.code AS scheme_code, "
        "(SELECT array_agg(cr.result_key_id ORDER BY cr.result_key_id) FROM case_result cr "
        " WHERE cr.case_id = ic.id) AS result_key_ids "
        "FROM investigation_case ic LEFT JOIN scheme s ON s.id = ic.scheme_id ORDER BY ic.id",
        (),
    )
    actions: dict[int, list[dict[str, Any]]] = {}
    for a in _dicts(conn, "SELECT * FROM case_action ORDER BY id", ()):
        actions.setdefault(a["case_id"], []).append(a)
    out = []
    for c in cases:
        ids = c["result_key_ids"] or []
        linked = [by_id[i] for i in ids if i in by_id]
        if ids and not linked:
            continue  # caso de outro analito (lista filtrada)
        is_open = c["status"] != "fechado"
        c["result_key_ids"] = ids
        c["accoes"] = actions.get(c["id"], [])
        c["pendentes_fecho"] = closure_problems(conn, c["id"]) if is_open else []
        c["rondas_seguintes"] = next_rounds(conn, linked)
        c["estado"] = (
            "tratada"
            if not is_open
            else "aguarda_ronda"
            if c["status"] == WAITING_STATUS
            else "em_tratamento"
        )
        out.append(c)
    return {"resultados": rows, "casos": out}
