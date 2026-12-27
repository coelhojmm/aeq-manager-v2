"""Tratamento registado de cada falha (caso, acções, comentários), para os relatórios.

Comum ao relatório mensal e ao relatório por período/comprovativo: os dois mostram o mesmo.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

import psycopg

CASE_STATUS = {
    "aberto": "aberto",
    "em_investigacao": "em investigação",
    "accao_definida": "acção definida",
    "verificacao_eficacia": "a aguardar a próxima ronda",
    "fechado": "fechado",
}
ACTION_KIND = {
    "imediata": "imediata",
    "correctiva": "correctiva",
    "preventiva": "preventiva",
    "verificacao": "verificação",
}

_PAREN_NOTE = re.compile(r"\s*\([^()]*\)\s*$")


def short_names(conn: psycopg.Connection[Any]) -> dict[int, str]:
    """Nome curto para impressão, por código Edeia (correcção de 20/12/2026).

    O nome do analito na aplicação traz por vezes notas internas (ex.: «RDW-CV (componente do
    hemograma 503; confirmado pela tabela de ETa)», «Proteína C Reactiva; no L13 …»). Para o
    relatório usa-se o nome oficial do catálogo CORE (Edeia) quando existe e está activo; senão
    o nome da aplicação sem a nota final entre parênteses nem o texto depois de «;».
    """
    out: dict[int, str] = {}
    for code, name, edeia in conn.execute(
        "SELECT a.code, a.name, c.name FROM analyte a "
        "LEFT JOIN core_analysis c ON c.edeia_code = a.code::text AND c.active"
    ).fetchall():
        if edeia and str(edeia).strip():
            out[int(code)] = str(edeia).strip()
            continue
        short = _PAREN_NOTE.sub("", str(name)).split(";")[0].strip() or str(name)
        out[int(code)] = short
    return out


def comments_by_result(
    conn: psycopg.Connection[Any], key_ids: list[int]
) -> dict[int, list[dict[str, Any]]]:
    out: dict[int, list[dict[str, Any]]] = defaultdict(list)
    if not key_ids:
        return out
    for kid, cid, text, author, at in conn.execute(
        """
        SELECT c.result_key_id, c.id, c.text, c.author, c.created_at FROM result_comment c
        WHERE c.result_key_id = ANY(%s)
          AND NOT EXISTS (SELECT 1 FROM result_comment n WHERE n.supersedes_id = c.id)
        ORDER BY c.result_key_id, c.id
        """,
        [key_ids],
    ).fetchall():
        out[kid].append({"id": cid, "texto": text, "autor": author, "em": at})
    return out


def cases_by_result(conn: psycopg.Connection[Any], key_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Caso mais recente de cada resultado, com acções e notas de evolução."""
    if not key_ids:
        return {}
    links = conn.execute(
        """
        SELECT DISTINCT ON (cr.result_key_id) cr.result_key_id, ic.id
        FROM case_result cr JOIN investigation_case ic ON ic.id = cr.case_id
        WHERE cr.result_key_id = ANY(%s)
        ORDER BY cr.result_key_id, ic.id DESC
        """,
        [key_ids],
    ).fetchall()
    case_ids = sorted({cid for _, cid in links})
    info = case_info(conn, case_ids)
    return {kid: info[cid] for kid, cid in links if cid in info}


def case_info(conn: psycopg.Connection[Any], case_ids: list[int]) -> dict[int, dict[str, Any]]:
    if not case_ids:
        return {}
    cases: dict[int, dict[str, Any]] = {}
    for (
        cid,
        status,
        category,
        subcategory,
        root,
        impact,
        description,
        owner,
        opened_at,
        closed_at,
    ) in conn.execute(
        "SELECT id, status, category, subcategory, root_cause, patient_impact, description, "
        "owner, opened_at, closed_at FROM investigation_case WHERE id = ANY(%s)",
        [case_ids],
    ).fetchall():
        cases[cid] = {
            "id": cid,
            "estado": CASE_STATUS.get(status, status),
            "estado_codigo": status,
            "causa": category,
            "subcategoria": subcategory,
            "causa_raiz": root,
            "impacto_doentes": impact,
            "descricao": description,
            "responsavel": owner,
            "aberto_em": opened_at,
            "fechado_em": closed_at,
            "accoes": [],
            "notas": [],
        }
    for cid, kind, desc, owner, due, done, effective in conn.execute(
        "SELECT case_id, kind, description, owner, due_date, done_at, effective "
        "FROM case_action WHERE case_id = ANY(%s) ORDER BY case_id, id",
        [case_ids],
    ).fetchall():
        cases[cid]["accoes"].append(
            {
                "tipo": ACTION_KIND.get(kind, kind),
                "descricao": desc,
                "responsavel": owner,
                "prazo": due,
                "concluida_em": done,
                "eficaz": effective,
            }
        )
    for cid, text, event_date, author in conn.execute(
        "SELECT case_id, text, event_date, author FROM v_case_note_current "
        "WHERE case_id = ANY(%s) ORDER BY case_id, id",
        [case_ids],
    ).fetchall():
        cases[cid]["notas"].append({"texto": text, "data": event_date, "autor": author})
    return cases


# ---------------------------------------------------------------------------------------------
# Resumo de uma falha (linha da tabela «Falhas do mês e decisões»)
# ---------------------------------------------------------------------------------------------
def summarize_action(case: dict[str, Any] | None) -> str:
    """Texto curto «justificação e acção decidida» a partir do caso."""
    if case is None:
        return ""
    parts: list[str] = []
    if case.get("causa_raiz"):
        parts.append(str(case["causa_raiz"]))
    for a in case.get("accoes", []):
        state = "concluída" if a["concluida_em"] else "por concluir"
        parts.append(f"Acção {a['tipo']}: {a['descricao']} ({state})")
    if case.get("impacto_doentes"):
        parts.append(f"Impacto nos doentes: {case['impacto_doentes']}")
    return " · ".join(parts)


def treatment_lines(row: dict[str, Any]) -> list[tuple[str, str]]:
    """Tratamento de uma falha em linhas (rótulo, texto), sem os comentários do resultado."""
    lines: list[tuple[str, str]] = []
    if row.get("decisao_final_texto"):
        lines.append(("Decisão após avaliação técnica", str(row["decisao_final_texto"])))
    case = row.get("caso") or {}
    if case.get("causa_raiz"):
        lines.append(("Justificação", str(case["causa_raiz"])))
    for a in case.get("accoes", []):
        done = a["concluida_em"]
        state = f"concluída em {done:%d/%m/%Y}" if done else "por concluir"
        lines.append((f"Acção {a['tipo']}", f"{a['descricao']} ({state})"))
    if case.get("impacto_doentes"):
        lines.append(("Impacto nos doentes", str(case["impacto_doentes"])))
    return lines


def failure_entry(row: dict[str, Any]) -> dict[str, Any]:
    case = row.get("caso")
    return {
        "result_key_id": row["result_key_id"],
        "subarea": row.get("subarea"),
        "programa": row["programa"],
        "ronda": row["ronda"],
        "data_tratamento": row["data_tratamento"],
        "analito": row["analito"],
        "codigo_edeia": row["codigo_edeia"],
        "amostra": row["amostra"],
        "equipamento": row["equipamento"],
        "resultado": row["resultado"],
        "operador": row["operador"],
        "qualitativo": row["qualitativo"],
        "unidade": row["unidade"],
        "bias_pct": row["bias_pct"],
        "eta_pct": row["eta_pct"],
        "sdi": row["sdi"],
        "frente_a": row["frente_a"],
        "imputavel_metodo": row["falha_metodo"],
        "causa": (case or {}).get("causa") or "por classificar",
        "subcategoria": (case or {}).get("subcategoria"),
        "justificacao_accao": summarize_action(case),
        "comentarios": [c["texto"] for c in row.get("comentarios", [])],
        "comentarios_ids": [c["id"] for c in row.get("comentarios", [])],
        "tratamento": treatment_lines(row),
        "caso_id": (case or {}).get("id"),
        "estado_caso": (case or {}).get("estado") or "sem caso",
    }
