"""Relatório mensal de AEQ (desenho aprovado por José Coelho a 20/12/2026).

Estrutura (como o relatório mensal de 2023, com o que lhe faltava):

  1. **Página de rosto** — indicadores do mês; ensaios tratados no mês (subárea → programa →
     ronda); falhas do mês com causa, justificação, acção decidida e estado do caso; pendentes e
     casos em aberto de meses anteriores; elaborado/validado.
  2. **Detalhe por ensaio/ronda** — resultados com as estatísticas de peer E de todos lado a lado
     (decisão de 20/12/2026: «como em 2023»), características da amostra, comparação entre
     equipamentos (critério < 2/3 ETa, 18/12/2026), falhas com o caso e comentários, ocorrências,
     critério aplicado e rastreabilidade.

Regras:
  * mês = data de tratamento do ensaio (decisão de 16/12/2026);
  * contagens = as de ``period_report`` (uma só fonte de cálculo): % falhas = falhas do método ÷
    resultados avaliados; administrativas/externas nos avaliados mas fora das falhas; avaliação
    técnica sem decisão final = pendente; não avaliáveis fora do denominador;
  * uma falha sem caso registado NÃO bloqueia o relatório: é assinalada e gera um aviso
    (decisão de 20/12/2026);
  * «Validado por» = responsável do cabeçalho, impresso, sem espaço para assinatura (20/12/2026);
  * Sigma não entra no mensal (N de um mês é pequeno; só semestral/anual — 20/12/2026).
"""

from __future__ import annotations

import calendar
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import psycopg

from aeq.domain.comparison import bias_pct, sdi
from aeq.services import sample_info
from aeq.services.evaluator import dec
from aeq.services.period_report import pct, period_report
from aeq.services.sigma_report import NO_AREA, subarea_map

REPORT_VERSION = "relatorio-mensal/2"
INTER_INSTRUMENT_FRACTION = Decimal(2) / Decimal(3)  # decisão de 18/12/2026
MONTHS_PT = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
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
NON_IMPUTABLE = ("administrativa/processual", "externa ao laboratório")
EPOCH = date(2000, 1, 1)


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


def month_bounds(year: int, month: int) -> tuple[date, date]:
    if not 1 <= month <= 12:
        raise ValueError("Mês inválido")
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def month_label(year: int, month: int) -> str:
    return f"{MONTHS_PT[month - 1]} de {year}"


def _round_sort(label: str) -> tuple[int, int, str]:
    """«25/6» → (25, 6): ordena rondas pelo ano e número, não alfabeticamente."""
    a, _, b = label.partition("/")
    try:
        return (int(a), int(b), label)
    except ValueError:
        return (9999, 9999, label)


# ---------------------------------------------------------------------------------------------
# Dados complementares por resultado (consultas em bloco, por result_key_id)
# ---------------------------------------------------------------------------------------------
def _group_stats(metrics: dict[str, Any], key: str) -> dict[str, Any]:
    g = (metrics or {}).get(key) or {}
    label = str(g.get("label") or "").split(" Copyright")[0].strip() or None  # ruído do PDF
    if label and label.startswith("All methods"):  # nos relatórios curtos junta o «Report info»
        label = "All methods"
    return {
        "grupo": label,
        "n": g.get("n"),
        "media": dec(g.get("x")),
        "sd": dec(g.get("sd")) if str(g.get("sd") or "").strip()[:1] not in ("<", ">") else None,
        "sd_literal": g.get("sd"),
        "cv_pct": dec(g.get("cv")),
    }


def _extras(conn: psycopg.Connection[Any], key_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Estatísticas peer/todos, critério, tabela ETa, decisão final técnica."""
    if not key_ids:
        return {}
    out: dict[int, dict[str, Any]] = {}
    for (
        kid,
        value,
        op,
        kind,
        metrics,
        rule_text,
        eta_file,
        crit_file,
        review_text,
        review_by,
        review_at,
    ) in conn.execute(
        """
        SELECT r.result_key_id, r.value_numeric, r.operator, r.value_kind, rr.metrics_literal,
               d.rule_text, eta.file_name, cri.file_name,
               tr.justification, tr.reviewer, tr.created_at
        FROM v_result_current r
        JOIN raw_result rr ON rr.id = r.raw_result_id
        LEFT JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current
        LEFT JOIN reference_table_version eta ON eta.id = d.eta_table_id
        LEFT JOIN reference_table_version cri ON cri.id = d.criteria_table_id
        LEFT JOIN v_technical_review_current tr ON tr.decision_id = d.id
        WHERE r.result_key_id = ANY(%s)
        """,
        [key_ids],
    ).fetchall():
        metrics = metrics or {}
        peer, alls = _group_stats(metrics, "peer"), _group_stats(metrics, "all")
        x = value if kind == "quantitativo" and op in (None, "=") else None
        # Peer: BIAS e z publicados pelo organizador. Todos: calculados por nós (como no motor).
        peer["bias_pct"], peer["sdi"] = dec(metrics.get("D%")), dec(metrics.get("z"))
        alls["bias_pct"] = bias_pct(x, alls["media"])
        alls["sdi"] = sdi(x, alls["media"], alls["sd"])
        out[kid] = {
            "peer": peer,
            "todos": alls,
            "criterio": rule_text,
            "tabela_eta": eta_file,
            "tabela_criterios": crit_file,
            "decisao_final": (
                {"justificacao": review_text, "por": review_by, "em": review_at}
                if review_text
                else None
            ),
        }
    return out


def _comments(conn: psycopg.Connection[Any], key_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    out: dict[int, list[dict[str, Any]]] = defaultdict(list)
    if not key_ids:
        return out
    for kid, text, author, at in conn.execute(
        """
        SELECT c.result_key_id, c.text, c.author, c.created_at FROM result_comment c
        WHERE c.result_key_id = ANY(%s)
          AND NOT EXISTS (SELECT 1 FROM result_comment n WHERE n.supersedes_id = c.id)
        ORDER BY c.result_key_id, c.id
        """,
        [key_ids],
    ).fetchall():
        out[kid].append({"texto": text, "autor": author, "em": at})
    return out


def _cases(conn: psycopg.Connection[Any], key_ids: list[int]) -> dict[int, dict[str, Any]]:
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
    info = _case_info(conn, case_ids)
    return {kid: info[cid] for kid, cid in links if cid in info}


def _case_info(conn: psycopg.Connection[Any], case_ids: list[int]) -> dict[int, dict[str, Any]]:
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


def _round_events(conn: psycopg.Connection[Any]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    out: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for code, rl, kind, effect, text, author, at in conn.execute(
        "SELECT s.code, e.round_label, e.kind, e.effect, e.text, e.author, e.created_at "
        "FROM round_event e JOIN scheme s ON s.id = e.scheme_id ORDER BY e.id"
    ).fetchall():
        out[(code, rl)].append(
            {"tipo": kind, "efeito": effect, "texto": text, "autor": author, "em": at}
        )
    return out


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


def _failure_entry(row: dict[str, Any]) -> dict[str, Any]:
    case = row.get("caso")
    return {
        "result_key_id": row["result_key_id"],
        "subarea": row["subarea"],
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
        "caso_id": (case or {}).get("id"),
        "estado_caso": (case or {}).get("estado") or "sem caso",
    }


def _inter_instrument(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Comparação entre equipamentos por analito × amostra (mesmo cálculo do ecrã)."""
    groups: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if (
            r["resultado"] is None
            or r["operador"] not in (None, "=")
            or not r["equipamento"]
            or r["contagem"] in ("educativo", "não submetido")
        ):
            continue
        groups[(r["analito"], r["codigo_edeia"], r["amostra"])].append(r)
    out: list[dict[str, Any]] = []
    for (analyte, code, sample), g in sorted(groups.items()):
        by_inst = {r["equipamento"]: Decimal(str(r["resultado"])) for r in g}
        if len(by_inst) < 2:
            continue
        xs = list(by_inst.values())
        mean = sum(xs, Decimal(0)) / len(xs)
        if mean <= 0:
            continue
        amp = (max(xs) - min(xs)) * 100 / mean
        etas = [Decimal(str(r["eta_pct"])) for r in g if r["eta_pct"] is not None]
        eta = min(etas) if etas else None
        limit = eta * INTER_INSTRUMENT_FRACTION if eta is not None else None
        out.append(
            {
                "analito": analyte,
                "codigo_edeia": code,
                "amostra": sample,
                "unidade": g[0]["unidade"],
                "valores": dict(sorted(by_inst.items())),
                "media": mean,
                "amplitude_pct": amp,
                "eta_pct": eta,
                "limite_pct": limit,
                "cumpre": None if limit is None else amp < limit,
            }
        )
    return out


# ---------------------------------------------------------------------------------------------
# Relatório
# ---------------------------------------------------------------------------------------------
def month_report(
    conn: psycopg.Connection[Any],
    *,
    year: int,
    month: int,
    responsible: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    date_from, date_to = month_bounds(year, month)
    base = period_report(
        conn, date_from=date_from, date_to=date_to, responsible=responsible, today=today
    )
    rows = base["resultados"]
    key_ids = [r["result_key_id"] for r in rows]
    extras = _extras(conn, key_ids)
    comments = _comments(conn, key_ids)
    cases = _cases(conn, key_ids)
    events = _round_events(conn)
    samples = sample_info.current_map(conn)
    by_analyte, by_scheme = subarea_map(conn)
    names = short_names(conn)

    for r in rows:
        r["analito_completo"] = r["analito"]
        r["analito"] = names.get(r["codigo_edeia"], r["analito"])
        r["subarea"] = by_analyte.get(
            (r["programa"], r["codigo_edeia"]), by_scheme.get(r["programa"], NO_AREA)
        )
        r.update(extras.get(r["result_key_id"], {}))
        r["comentarios"] = comments.get(r["result_key_id"], [])
        r["caso"] = cases.get(r["result_key_id"])
        r["caracteristicas"] = samples.get((r["programa"], r["ronda"], r["amostra"]))
        r["falha_criterio"] = r["decisao"].startswith("Falha")
        # Grupo da decisão para mostrar: RDW, cTnI… avaliados só frente ao peer (flag do motor).
        if r["frente_a"] is None and "só frente ao peer" in (r["justificacao"] or ""):
            r["frente_a"] = "só peer"

    # Ensaios (programa × ronda) do mês.
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        grouped[(r["programa"], r["ronda"])].append(r)
    ensaios: list[dict[str, Any]] = []
    for (code, rl), g in grouped.items():
        subareas = sorted({r["subarea"] for r in g})
        evaluated = sum(1 for r in g if r["no_denominador"])
        failures = sum(1 for r in g if r["falha_metodo"])
        non_imp = sum(1 for r in g if r["falha_criterio"] and r["no_denominador"])
        non_imp -= failures
        g.sort(
            key=lambda r: (
                r["subarea"],
                r["analito"],
                r["amostra"],
                str(r["equipamento"] or ""),
            )
        )
        ensaios.append(
            {
                "subareas": subareas,
                "subarea": " / ".join(subareas),
                "organizador": g[0]["organizador"],
                "programa": code,
                "programa_nome": g[0]["programa_nome"],
                "ronda": rl,
                "data_tratamento": g[0]["data_tratamento"],
                "resultados_total": len(g),
                "avaliados": evaluated,
                "analitos": len({r["codigo_edeia"] for r in g}),
                "falhas": failures,
                "pct_falhas": pct(failures, evaluated),
                "falhas_nao_imputaveis": non_imp,
                "pendentes": sum(1 for r in g if r["contagem"].startswith("pendente")),
                "nao_avaliaveis": sum(1 for r in g if r["contagem"].startswith("não avaliável")),
                "fora_outros": sum(
                    1
                    for r in g
                    if not r["no_denominador"]
                    and not r["contagem"].startswith(("pendente", "não avaliável"))
                ),
                "criterios": sorted({r["criterio"] for r in g if r.get("criterio")}),
                "tabelas_eta": sorted({r["tabela_eta"] for r in g if r.get("tabela_eta")}),
                "tabelas_criterios": sorted(
                    {r["tabela_criterios"] for r in g if r.get("tabela_criterios")}
                ),
                "documentos": sorted(
                    {(r["documento"], r["documento_sha256"]) for r in g}, key=lambda d: d[0]
                ),
                "ocorrencias": events.get((code, rl), []),
                "amostras": [
                    {"amostra": s, "caracteristicas": samples.get((code, rl, s))}
                    for s in sorted({r["amostra"] for r in g})
                ],
                "resultados": g,
                "comparacao_equipamentos": _inter_instrument(g),
                "falhas_lista": [_failure_entry(r) for r in g if r["falha_criterio"]],
            }
        )
    ensaios.sort(key=lambda e: (e["subarea"], e["programa"], _round_sort(e["ronda"])))
    failures_all = [f for e in ensaios for f in e["falhas_lista"]]

    previous = _previous_pending(conn, date_from, today=today)
    warnings: list[str] = []
    no_case = [f for f in failures_all if f["caso_id"] is None]
    if no_case:
        warnings.append(
            f"{len(no_case)} falha(s) do mês sem caso registado: a causa, a justificação e a "
            "acção estão por registar."
        )
    unclassified = [
        f for f in failures_all if f["caso_id"] is not None and f["causa"] == "por classificar"
    ]
    if unclassified:
        warnings.append(f"{len(unclassified)} falha(s) com caso mas causa por classificar.")
    s = base["resumo"]
    if s["avaliacao_tecnica"]:
        warnings.append(
            f"{s['avaliacao_tecnica']} resultado(s) do mês a aguardar decisão final após "
            "avaliação técnica (fora do denominador até lá)."
        )
    if s["ensaios_sem_data_tratamento"]:
        warnings.append(
            "Ensaios sem data de tratamento (não entram em nenhum mês): "
            + ", ".join(s["ensaios_sem_data_tratamento"])
            + "."
        )
    missing_samples = [
        f"{e['programa']} {e['ronda']} {a['amostra']}"
        for e in ensaios
        for a in e["amostras"]
        if not a["caracteristicas"]
    ]
    return {
        "versao": REPORT_VERSION,
        "titulo": "Avaliação Externa da Qualidade — Relatório mensal",
        "ano": year,
        "mes": month,
        "mes_nome": month_label(year, month),
        "desde": date_from,
        "ate": date_to,
        "area": s["area"],
        "validado_por": s["responsavel"],
        "elaborado_em": s["elaborado_em"],
        "resumo": {**s, "ensaios_tratados": len(ensaios)},
        "ensaios": ensaios,
        "falhas": failures_all,
        "falhas_sem_caso": len(no_case),
        "pendentes_anteriores": previous,
        "amostras_sem_caracteristicas": missing_samples,
        "avisos": warnings,
        "documentos": base["documentos"],
    }


def _previous_pending(
    conn: psycopg.Connection[Any], date_from: date, *, today: date | None
) -> dict[str, list[dict[str, Any]]]:
    """Pendências de ensaios tratados ANTES do mês (para nada se perder ao mudar de mês)."""
    empty: dict[str, list[dict[str, Any]]] = {
        "avaliacao_tecnica": [],
        "falhas_sem_caso": [],
        "casos_abertos": [],
    }
    before = date_from - timedelta(days=1)
    if before < EPOCH:
        return empty
    prev = period_report(conn, date_from=EPOCH, date_to=before, today=today)["resultados"]
    ids = [r["result_key_id"] for r in prev]
    cases = _cases(conn, ids)
    by_analyte, by_scheme = subarea_map(conn)
    names = short_names(conn)

    def brief(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "result_key_id": r["result_key_id"],
            "subarea": by_analyte.get(
                (r["programa"], r["codigo_edeia"]), by_scheme.get(r["programa"], NO_AREA)
            ),
            "programa": r["programa"],
            "ronda": r["ronda"],
            "data_tratamento": r["data_tratamento"],
            "analito": names.get(r["codigo_edeia"], r["analito"]),
            "amostra": r["amostra"],
            "equipamento": r["equipamento"],
            "decisao": r["decisao"],
        }

    out = dict(empty)
    out["avaliacao_tecnica"] = [
        brief(r) for r in prev if r["contagem"] == "pendente (avaliação técnica)"
    ]
    out["falhas_sem_caso"] = [
        brief(r)
        for r in prev
        if r["decisao"].startswith("Falha")
        and r["no_denominador"]
        and r["result_key_id"] not in cases
    ]
    # Casos em aberto ligados a resultados de meses anteriores (um por caso).
    open_cases: dict[int, dict[str, Any]] = {}
    for r in prev:
        c = cases.get(r["result_key_id"])
        if c is None or c["estado_codigo"] == "fechado":
            continue
        entry = open_cases.setdefault(
            c["id"],
            {
                "caso_id": c["id"],
                "estado": c["estado"],
                "causa": c["causa"] or "por classificar",
                "aberto_em": c["aberto_em"],
                "responsavel": c["responsavel"],
                "programas": set(),
                "analitos": set(),
                "resultados": 0,
            },
        )
        entry["programas"].add(f"{r['programa']} {r['ronda']}")
        entry["analitos"].add(names.get(r["codigo_edeia"], r["analito"]))
        entry["resultados"] += 1
    out["casos_abertos"] = [
        {**e, "programas": sorted(e["programas"]), "analitos": sorted(e["analitos"])}
        for e in sorted(open_cases.values(), key=lambda e: e["caso_id"])
    ]
    return out


def months_with_data(conn: psycopg.Connection[Any]) -> list[dict[str, Any]]:
    """Meses com ensaios tratados (para o seletor do ecrã), mais recentes primeiro."""
    return [
        {"ano": int(y), "mes": int(m), "ensaios": int(n), "nome": month_label(int(y), int(m))}
        for y, m, n in conn.execute(
            "SELECT extract(year FROM treated_on), extract(month FROM treated_on), "
            "count(*) FROM v_round_treatment_current GROUP BY 1, 2 ORDER BY 1 DESC, 2 DESC"
        ).fetchall()
    ]
