"""Avaliação persistida dos resultados vigentes pelo critério do departamento.

Para cada resultado vigente (v_result_current), com uma versão da tabela de critérios e uma
versão da tabela de ETa:
  1. escolhe o grupo de comparação (aeq.domain.comparison): peer se n ≥ 10, senão todos;
  2. usa BIAS% e SDI PUBLICADOS (peer) ou CALCULADOS (todos), registando a origem;
  3. aplica a regra BIAS/SDI do programa (aeq.domain.rules) com o ETa do código Edeia;
  4. grava uma decisão com todas as entradas. Já existindo decisão vigente para a mesma
     versão do resultado e as mesmas versões das tabelas, nada muda (idempotente); com tabelas
     diferentes, a decisão anterior deixa de ser vigente e é criada uma nova.
"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from aeq.domain.comparison import (
    ComparisonChoice,
    ComparisonGroup,
    GroupStats,
    bias_pct,
    choose_comparison,
)
from aeq.domain.comparison import sdi as sdi_calc
from aeq.domain.rules import (
    Outcome,
    TargetTraceability,
    evaluate_censored,
    parse_bias_sdi_rule,
)
from aeq.eta_table import EtaTable, load_eta_table
from aeq.services.catalog import CONFIG_DIR
from aeq.services.criteria_table import load_criteria_table

ENGINE_VERSION = "criterio-departamento/4"
# 2: resultados censurados (16/12/2026)
# 3: analitos sem comparação com «todos» (config/comparacao/sem_comparacao_todos.csv, 17/12/2026)
# 4: assinala «só frente ao peer group»; a versão gravada inclui o SHA da lista, para que uma
#    alteração à lista provoque reavaliação

SO_PEER_FLAG = (
    "Só frente ao peer group: analito sem comparação com todos os métodos (decisão do laboratório)"
)
NO_ALL_FILE = CONFIG_DIR / "comparacao" / "sem_comparacao_todos.csv"


def load_no_all_codes(path: Path = NO_ALL_FILE) -> dict[str, str]:
    """Analitos (código Edeia) que nunca se comparam com «todos os métodos» → motivo."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["codigo_edeia"].strip(): r["motivo"].strip() for r in csv.DictReader(f)}


_OUTCOME_CODE = {
    Outcome.ACCEPTABLE: "aceitavel",
    Outcome.METHOD_FAILURE: "falha",
    Outcome.PENDING_ETA: "pendente_eta",
    Outcome.NOT_ASSESSABLE: "nao_avaliavel",
    Outcome.TECHNICAL_REVIEW: "avaliacao_tecnica",
}


@dataclass
class EvaluationReport:
    evaluated: int = 0
    unchanged: int = 0
    superseded: int = 0
    outcomes: dict[str, int] = field(default_factory=dict)


def dec(literal: object) -> Decimal | None:
    """Literal publicado → Decimal; ausente, '-' ou censurado → None (ausente ≠ 0)."""
    if literal is None:
        return None
    text = str(literal).replace("%", "").replace(",", ".").strip()
    if not text or text == "-" or text[0] in "<>≤≥":
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def decision_target(
    group: str | None, target_numeric: object, metrics_literal: dict[str, Any] | None
) -> Decimal | None:
    """Valor de referência do grupo USADO na decisão (o que deve aparecer como «alvo»).

    «todos» → média de todos os métodos publicada; peer (ou nenhum grupo válido) → valor-alvo
    atribuído pelo organizador ao peer group. Mostrar o alvo do peer ao lado de um BIAS
    calculado frente a «todos» induz em erro (L77 leucócitos, 18/12/2026).
    """
    if group == "todos":
        return dec(((metrics_literal or {}).get("all") or {}).get("x"))
    return dec(target_numeric)


def _int(literal: object) -> int | None:
    text = str(literal or "").strip()
    return int(text) if text.isdigit() else None


def _register_table(
    conn: psycopg.Connection[Any], kind: str, path: Path, sha: str, actor: str
) -> int:
    row = conn.execute(
        "INSERT INTO reference_table_version (kind, file_name, sha256, loaded_by) "
        "VALUES (%s, %s, %s, %s) ON CONFLICT (kind, sha256) DO NOTHING RETURNING id",
        (kind, path.name, sha, actor),
    ).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT id FROM reference_table_version WHERE kind = %s AND sha256 = %s", (kind, sha)
        ).fetchone()
    assert row is not None
    return int(row[0])


def evaluate_current(
    conn: psycopg.Connection[Any],
    *,
    criteria_path: Path,
    eta_path: Path,
    actor: str,
    no_all_path: Path | None = None,
) -> EvaluationReport:
    criteria = load_criteria_table(criteria_path)
    criteria_sha = criteria.sha256
    no_all_file = NO_ALL_FILE if no_all_path is None else no_all_path
    no_all = load_no_all_codes(no_all_file)
    no_all_sha = (
        hashlib.sha256(no_all_file.read_bytes()).hexdigest()[:12] if no_all_file.exists() else "-"
    )
    engine = f"{ENGINE_VERSION}+sem-todos:{no_all_sha}"
    eta: EtaTable = load_eta_table(eta_path)
    out = EvaluationReport()
    with conn.transaction():
        crit_id = _register_table(conn, "criterios", criteria_path, criteria_sha, actor)
        eta_id = _register_table(conn, "eta", eta_path, eta.sha256, actor)
        rows = conn.execute(
            "SELECT r.result_version_id, s.code, s.org_code, r.analyte_code, r.value_kind, "
            "r.operator, "
            "r.value_numeric, r.target_numeric, r.n_participants, rr.sd_literal, "
            "rr.metrics_literal, d.id, d.criteria_table_id, d.eta_table_id, d.engine_version "
            "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
            "JOIN raw_result rr ON rr.id = r.raw_result_id "
            "LEFT JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current "
            "ORDER BY r.result_version_id"
        ).fetchall()
        for (
            rv_id,
            scheme_code,
            org_code,
            code,
            kind,
            op,
            x_num,
            target,
            n_peer,
            sd_lit,
            metrics,
            cur_id,
            cur_crit,
            cur_eta,
            cur_engine,
        ) in rows:
            if (
                cur_id is not None
                and cur_crit == crit_id
                and cur_eta == eta_id
                and cur_engine == engine
            ):
                out.unchanged += 1
                continue
            crow, _ = criteria.find(scheme_code, org_code)
            rule_text = crow["Criterio Falha"] if crow else "(programa sem linha na tabela)"
            rule = parse_bias_sdi_rule(rule_text) if crow else None
            choice = eta.choose(str(code))
            x = x_num if kind == "quantitativo" and op == "=" else None
            allm = (metrics or {}).get("all") or {}
            peer = GroupStats(n=n_peer, mean=target, sd=dec(sd_lit), cv_pct=None)
            all_g = GroupStats(
                n=_int(allm.get("n")),
                mean=dec(allm.get("x")),
                sd=dec(allm.get("sd")),
                cv_pct=dec(allm.get("cv")),
            )
            comp = choose_comparison(peer, all_g)
            if comp.group is ComparisonGroup.ALL and str(code) in no_all:
                comp = ComparisonChoice(
                    None,
                    f"peer group com n={peer.n} < 10 e analito sem comparação com todos os "
                    f"métodos: {no_all[str(code)]}",
                    (SO_PEER_FLAG,),
                )
            if comp.group is ComparisonGroup.ALL:
                b, s = bias_pct(x, all_g.mean), sdi_calc(x, all_g.mean, all_g.sd)
                b_or = s_or = "calculado"
                group_n = all_g.n
            else:
                b, s = dec((metrics or {}).get("D%")), dec((metrics or {}).get("z"))
                b_or = s_or = "publicado"
                group_n = peer.n
            censored = kind == "quantitativo" and op in ("<", "≤", ">", "≥")
            if rule is None:
                outcome, why = (
                    Outcome.NOT_ASSESSABLE,
                    "programa sem critério BIAS/SDI interpretável",
                )
            elif censored:
                # Nunca usar o D%/z publicado nem o limite como se fosse o valor.
                r2 = replace(rule, eta_pct=choice.eta_pct if choice else None)
                g_mean, g_sd = (
                    (all_g.mean, all_g.sd)
                    if comp.group is ComparisonGroup.ALL
                    else (target, peer.sd)
                )
                outcome, why, b, s = evaluate_censored(
                    r2, op, x_num, g_mean, g_sd, TargetTraceability.CONSENSUS, group_n
                )
                b_or = s_or = "calculado"  # melhor caso do intervalo (ver justificação)
            else:
                r2 = replace(rule, eta_pct=choice.eta_pct if choice else None)
                outcome, why = r2.evaluate(b, s, TargetTraceability.CONSENSUS, group_n)
            if SO_PEER_FLAG in comp.flags:
                why = f"{why} [só frente ao peer group]"
            if cur_id is not None:
                conn.execute("UPDATE decision SET is_current = false WHERE id = %s", (cur_id,))
                out.superseded += 1
            first = choice.entries[0] if choice else None
            conn.execute(
                "INSERT INTO decision (result_version_id, criteria_table_id, eta_table_id, "
                "rule_text, sdi_limit, eta_pct, eta_source, eta_note, target_traceability, "
                "comparison_group, comparison_reason, comparison_flags, group_n, bias_pct, "
                "bias_origin, sdi, sdi_origin, outcome, justification, engine_version, "
                "created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'ANC/VANRSR', %s, %s, %s, "
                "%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    rv_id,
                    crit_id,
                    eta_id,
                    rule_text,
                    rule.sdi_limit if rule else None,
                    choice.eta_pct if choice else None,
                    first.source if first else None,
                    choice.note if choice else None,
                    comp.group.value if comp.group else None,
                    comp.reason,
                    Jsonb(list(comp.flags)),
                    group_n,
                    b,
                    b_or if b is not None else None,
                    s,
                    s_or if s is not None else None,
                    _OUTCOME_CODE[outcome],
                    why,
                    engine,
                    actor,
                ),
            )
            out.evaluated += 1
            key = _OUTCOME_CODE[outcome]
            out.outcomes[key] = out.outcomes.get(key, 0) + 1
        conn.execute(
            "INSERT INTO audit_log (actor, action, entity, entity_id, details) "
            "VALUES (%s, 'avaliar', 'decision', 'lote', %s)",
            (
                actor,
                Jsonb(
                    {
                        "criterios": criteria_path.name,
                        "eta": eta.file_name,
                        "avaliados": out.evaluated,
                        "sem_alteracao": out.unchanged,
                        "substituidas": out.superseded,
                        "resultados": out.outcomes,
                    }
                ),
            ),
        )
    return out
