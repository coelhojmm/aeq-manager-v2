"""Registos humanos: comentários, ocorrências de ensaio, casos de investigação e acções.

Princípios (fatia C):

* Tudo tem autor e data; nada se apaga. Editar um comentário (ou uma nota de caso) cria uma
  versão nova que substitui a anterior, com quem editou e quando; ocorrências de ensaio são
  imutáveis; cada alteração de um caso fica em ``case_history``
  (escrito por gatilho na base, não depende deste código).
* Falha administrativa ≠ falha do método (I2): a classificação do caso decide o que conta.
  Causa desconhecida fica "indeterminada", nunca "analítica".
* Cada operação escreve também em ``audit_log``.

Regras de fecho de caso (APROVADAS pelo responsável científico em 15/12/2026; inspiradas na
secção 5 do Plano de AEQ do departamento):

* qualquer caso: categoria obrigatória;
* categoria diferente de "indeterminada": causa provável obrigatória;
* "analítica/metodológica": avaliação de impacto nos doentes e ≥ 1 acção correctiva concluída.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from aeq.domain.taxonomy import FailureCategory
from aeq.domain.treatment import WAITING_STATUS

ROUND_EVENT_KINDS = ("amostras_danificadas", "transporte", "erro_organizador", "outra")
ROUND_EVENT_EFFECTS = ("so_registo", "excluir_ronda", "excluir_analitos")
ACTION_KINDS = ("correctiva", "preventiva", "imediata", "verificacao")
CASE_STATUSES = ("aberto", "em_investigacao", "accao_definida", "verificacao_eficacia")
PENDING_OUTCOMES = ("falha", "avaliacao_tecnica")


class RecordError(ValueError):
    """Pedido inválido (mensagem destinada ao utilizador)."""


def _audit(
    conn: psycopg.Connection[Any],
    actor: str,
    action: str,
    entity: str,
    entity_id: int,
    **details: Any,
) -> None:
    conn.execute(
        "INSERT INTO audit_log (actor, action, entity, entity_id, details) VALUES (%s,%s,%s,%s,%s)",
        (actor, action, entity, str(entity_id), Jsonb(details)),
    )


def _one(conn: psycopg.Connection[Any], sql: str, params: Sequence[Any]) -> Any:
    row = conn.execute(sql, params).fetchone()
    return None if row is None else row[0]


# ---------------------------------------------------------------------------------------------
# Comentários por resultado
# ---------------------------------------------------------------------------------------------
def add_result_comment(
    conn: psycopg.Connection[Any],
    *,
    result_key_id: int,
    text: str,
    author: str,
    supersedes_id: int | None = None,
    event_date: date | None = None,
) -> int:
    """Acrescenta um comentário; ``supersedes_id`` marca-o como nova versão de outro.

    Qualquer resultado pode ser comentado, também os aceitáveis (27/12/2026).
    """
    if len(text.strip()) < 3:
        raise RecordError("Comentário vazio")
    if supersedes_id is not None:
        old = conn.execute(
            "SELECT result_key_id, text, event_date FROM result_comment WHERE id=%s FOR UPDATE",
            (supersedes_id,),
        ).fetchone()
        if old is None:
            raise RecordError(f"Comentário {supersedes_id} não existe")
        if old[0] != result_key_id:
            raise RecordError("Um comentário só pode substituir outro do mesmo resultado")
        if _one(conn, "SELECT id FROM result_comment WHERE supersedes_id=%s", (supersedes_id,)):
            raise RecordError(f"Comentário {supersedes_id} já foi substituído")
        if (old[1], old[2]) == (text.strip(), event_date):
            raise RecordError("Sem alterações a guardar")
    cid = int(
        _one(
            conn,
            "INSERT INTO result_comment (result_key_id, text, author, supersedes_id, event_date) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (result_key_id, text.strip(), author.strip(), supersedes_id, event_date),
        )
    )
    _audit(
        conn,
        author,
        "comentar",
        "result_comment",
        cid,
        result_key_id=result_key_id,
        supersedes_id=supersedes_id,
    )
    return cid


# ---------------------------------------------------------------------------------------------
# Ocorrências de ensaio (ronda)
# ---------------------------------------------------------------------------------------------
def record_round_event(
    conn: psycopg.Connection[Any],
    *,
    scheme_id: int,
    round_label: str,
    kind: str,
    effect: str,
    text: str,
    author: str,
    analyte_codes: Sequence[int] | None = None,
) -> int:
    """Regista uma ocorrência que afecta um ensaio inteiro ou alguns dos seus analitos.

    ``effect`` declara o que o relatório mensal deve fazer: ``so_registo`` (nada muda),
    ``excluir_ronda`` ou ``excluir_analitos`` (com ``analyte_codes``).
    """
    if kind not in ROUND_EVENT_KINDS:
        raise RecordError(f"Tipo de ocorrência inválido: {kind}")
    if effect not in ROUND_EVENT_EFFECTS:
        raise RecordError(f"Efeito inválido: {effect}")
    codes = sorted(set(analyte_codes or ()))
    if (effect == "excluir_analitos") != bool(codes):
        raise RecordError("Indique os analitos se, e só se, o efeito for excluir_analitos")
    eid = int(
        _one(
            conn,
            "INSERT INTO round_event (scheme_id, round_label, kind, effect, analyte_codes, text, "
            "author) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (scheme_id, round_label, kind, effect, codes or None, text.strip(), author.strip()),
        )
    )
    _audit(
        conn,
        author,
        "registar_ocorrencia",
        "round_event",
        eid,
        scheme_id=scheme_id,
        round_label=round_label,
        kind=kind,
        effect=effect,
        analyte_codes=codes,
    )
    return eid


# ---------------------------------------------------------------------------------------------
# Casos de investigação
# ---------------------------------------------------------------------------------------------
def _category(value: str | None) -> FailureCategory | None:
    if value is None:
        return None
    try:
        return FailureCategory(value)
    except ValueError as exc:
        raise RecordError(f"Categoria inválida: {value}") from exc


def open_case(
    conn: psycopg.Connection[Any],
    *,
    author: str,
    description: str,
    result_key_ids: Sequence[int] = (),
    scheme_id: int | None = None,
    round_label: str | None = None,
    category: str | None = None,
    subcategory: str | None = None,
) -> int:
    """Abre um caso ligado a resultados e/ou a um ensaio sem resultado (ex.: não submissão)."""
    if not result_key_ids and scheme_id is None:
        raise RecordError("Um caso tem de estar ligado a resultados ou a um ensaio")
    if (scheme_id is None) != (round_label is None):
        raise RecordError("Programa e ronda indicam-se em conjunto")
    cat = _category(category)
    busy = conn.execute(
        "SELECT ic.id FROM case_result cr JOIN investigation_case ic ON ic.id = cr.case_id "
        "WHERE cr.result_key_id = ANY(%s) AND ic.status <> 'fechado' LIMIT 1",
        (list(result_key_ids),),
    ).fetchone()
    if busy is not None:
        raise RecordError(f"Resultado já em tratamento no caso {busy[0]}")
    case_id = int(
        _one(
            conn,
            "INSERT INTO investigation_case (opened_by, category, subcategory, description, "
            "scheme_id, round_label) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (author, cat, subcategory or None, description.strip(), scheme_id, round_label),
        )
    )
    for rk in sorted(set(result_key_ids)):
        conn.execute(
            "INSERT INTO case_result (case_id, result_key_id) VALUES (%s,%s)", (case_id, rk)
        )
    _audit(
        conn,
        author,
        "abrir_caso",
        "investigation_case",
        case_id,
        result_key_ids=sorted(set(result_key_ids)),
        scheme_id=scheme_id,
        round_label=round_label,
        category=cat,
    )
    return case_id


def _open_status(conn: psycopg.Connection[Any], case_id: int) -> str:
    status = _one(conn, "SELECT status FROM investigation_case WHERE id=%s", (case_id,))
    if status is None:
        raise RecordError(f"Caso {case_id} não existe")
    if status == "fechado":
        raise RecordError(f"Caso {case_id} está fechado")
    return str(status)


def update_case(
    conn: psycopg.Connection[Any],
    case_id: int,
    *,
    actor: str,
    status: str | None = None,
    category: str | None = None,
    subcategory: str | None = None,
    root_cause: str | None = None,
    patient_impact: str | None = None,
    owner: str | None = None,
    due_date: date | None = None,
) -> None:
    """Actualiza os campos indicados (None = manter; texto vazio = retirar).

    Só se grava o que mudou, para a cronologia não repetir campos iguais.
    """
    _open_status(conn, case_id)
    if status is not None and status not in CASE_STATUSES:
        raise RecordError(f"Estado inválido: {status} (para fechar use close_case)")
    names = (
        "status",
        "category",
        "subcategory",
        "root_cause",
        "patient_impact",
        "owner",
        "due_date",
    )
    row = conn.execute(
        f"SELECT {', '.join(names)} FROM investigation_case WHERE id=%s FOR UPDATE", (case_id,)
    ).fetchone()
    assert row is not None  # verificado em _open_status
    current = dict(zip(names, row, strict=True))
    fields: dict[str, Any] = {
        "status": status,
        "category": _category(category),
        "subcategory": subcategory,
        "root_cause": root_cause,
        "patient_impact": patient_impact,
        "owner": owner,
        "due_date": due_date,
    }
    changes: dict[str, Any] = {}
    for name, value in fields.items():
        if value is None:
            continue
        new = (value.strip() or None) if isinstance(value, str) else value
        if new != current[name]:
            changes[name] = new
    if not changes:
        return
    if "status" in changes:
        _check_status(conn, case_id, {**current, **changes})
    sets = ", ".join(f"{k}=%s" for k in changes)
    conn.execute(f"UPDATE investigation_case SET {sets} WHERE id=%s", (*changes.values(), case_id))
    _audit(
        conn,
        actor,
        "actualizar_caso",
        "investigation_case",
        case_id,
        **{k: None if v is None else str(v) for k, v in changes.items()},
    )


def _check_status(conn: psycopg.Connection[Any], case_id: int, new: dict[str, Any]) -> None:
    """O estado tem de corresponder ao que está registado. «Acção definida» exige uma acção
    (18/12/2026). «Aguarda próxima ronda» exige categoria e causa, mas não uma acção concluída:
    há falhas em que só a ronda seguinte esclarece a causa (27/12/2026)."""
    if new["status"] == "accao_definida" and not _one(
        conn, "SELECT count(*) FROM case_action WHERE case_id=%s", (case_id,)
    ):
        raise RecordError(
            f"Caso {case_id}: «Acção definida» exige pelo menos uma acção registada "
            "(registe a acção; o estado passa automaticamente)"
        )
    if new["status"] == WAITING_STATUS:
        if new["category"] is None:
            raise RecordError("Para aguardar a próxima ronda, registe primeiro a categoria")
        if new["category"] != FailureCategory.UNDETERMINED and not new["root_cause"]:
            raise RecordError("Para aguardar a próxima ronda, registe primeiro a causa provável")


def add_action(
    conn: psycopg.Connection[Any],
    case_id: int,
    *,
    actor: str,
    kind: str,
    description: str,
    owner: str,
    due_date: date | None = None,
    done: bool = False,
) -> int:
    """Regista uma acção; ``done`` = já concluída (poupa um passo quando se regista depois)."""
    current = _open_status(conn, case_id)
    if kind not in ACTION_KINDS:
        raise RecordError(f"Tipo de acção inválido: {kind}")
    aid = int(
        _one(
            conn,
            "INSERT INTO case_action (case_id, kind, description, owner, due_date) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (case_id, kind, description.strip(), owner, due_date),
        )
    )
    _audit(conn, actor, "definir_accao", "case_action", aid, case_id=case_id, kind=kind)
    if current in ("aberto", "em_investigacao"):
        # Registar uma acção faz avançar o caso para «Acção definida» (o histórico fica na base).
        conn.execute(
            "UPDATE investigation_case SET status='accao_definida' WHERE id=%s", (case_id,)
        )
        _audit(
            conn,
            actor,
            "actualizar_caso",
            "investigation_case",
            case_id,
            status="accao_definida",
            motivo="automático: acção registada",
        )
    if done:
        complete_action(conn, aid, actor=actor)
    return aid


def complete_action(
    conn: psycopg.Connection[Any], action_id: int, *, actor: str, effective: bool | None = None
) -> None:
    """Marca a acção como concluída (agora) e, se já se souber, se foi eficaz."""
    row = conn.execute(
        "SELECT case_id, done_at FROM case_action WHERE id=%s", (action_id,)
    ).fetchone()
    if row is None:
        raise RecordError(f"Acção {action_id} não existe")
    if row[1] is not None:
        raise RecordError(f"Acção {action_id} já estava concluída")
    conn.execute(
        "UPDATE case_action SET done_at=now(), effective=%s WHERE id=%s", (effective, action_id)
    )
    _audit(
        conn, actor, "concluir_accao", "case_action", action_id, case_id=row[0], effective=effective
    )


def closure_problems(conn: psycopg.Connection[Any], case_id: int) -> list[str]:
    """O que falta para o caso poder ser fechado (lista vazia = pode fechar). A interface mostra
    esta lista antes de o utilizador tentar fechar (pedido de 18/12/2026)."""
    row = conn.execute(
        "SELECT category, root_cause, patient_impact FROM investigation_case WHERE id=%s",
        (case_id,),
    ).fetchone()
    if row is None:
        raise RecordError(f"Caso {case_id} não existe")
    category, root_cause, impact = row
    problems: list[str] = []
    if category is None:
        problems.append("categoria por definir")
    elif category != FailureCategory.UNDETERMINED and not (root_cause or "").strip():
        problems.append("causa provável por registar")
    if category == FailureCategory.ANALYTICAL:
        if not (impact or "").strip():
            problems.append("avaliação de impacto nos doentes por registar")
        done = _one(
            conn,
            "SELECT count(*) FROM case_action WHERE case_id=%s AND kind='correctiva' "
            "AND done_at IS NOT NULL",
            (case_id,),
        )
        if not done:
            problems.append("nenhuma acção correctiva concluída")
    return problems


def add_case_note(
    conn: psycopg.Connection[Any],
    case_id: int,
    *,
    author: str,
    text: str,
    event_date: date | None = None,
    supersedes_id: int | None = None,
) -> int:
    """Acrescenta uma nota ao caso aberto; ``supersedes_id`` marca-a como edição de outra."""
    _open_status(conn, case_id)
    if len(text.strip()) < 3:
        raise RecordError("Nota vazia")
    if supersedes_id is not None:
        old = conn.execute(
            "SELECT case_id, text, event_date FROM case_note WHERE id=%s FOR UPDATE",
            (supersedes_id,),
        ).fetchone()
        if old is None or old[0] != case_id:
            raise RecordError(f"Nota {supersedes_id} não existe neste caso")
        if _one(conn, "SELECT id FROM case_note WHERE supersedes_id=%s", (supersedes_id,)):
            raise RecordError(f"Nota {supersedes_id} já foi substituída")
        if (old[1], old[2]) == (text.strip(), event_date):
            raise RecordError("Sem alterações a guardar")
    nid = int(
        _one(
            conn,
            "INSERT INTO case_note (case_id, text, event_date, author, supersedes_id) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (case_id, text.strip(), event_date, author, supersedes_id),
        )
    )
    _audit(
        conn,
        author,
        "nota_caso",
        "case_note",
        nid,
        case_id=case_id,
        supersedes_id=supersedes_id,
    )
    return nid


FINAL_OUTCOMES = ("aceitavel", "falha", "nao_avaliavel")


def record_final_decision(
    conn: psycopg.Connection[Any],
    result_key_id: int,
    *,
    outcome: str,
    justification: str,
    reviewer: str,
) -> int:
    """Decisão final de um resultado «requer avaliação técnica» (migração 0014).

    Fica presa à decisão automática vigente; uma nova decisão final substitui a anterior (o
    histórico mantém-se). A decisão automática não é alterada.
    """
    if outcome not in FINAL_OUTCOMES:
        raise RecordError(f"Decisão final inválida: {outcome}")
    if len(justification.strip()) < 10:
        raise RecordError("Justificação obrigatória (mínimo 10 caracteres)")
    row = conn.execute(
        "SELECT decision_id, outcome FROM v_decision_current WHERE result_key_id=%s",
        (result_key_id,),
    ).fetchone()
    if row is None:
        raise RecordError(f"Resultado {result_key_id} sem decisão vigente")
    if row[1] != "avaliacao_tecnica":
        raise RecordError("Só resultados «requer avaliação técnica» admitem decisão final")
    rid = int(
        _one(
            conn,
            "INSERT INTO technical_review (decision_id, final_outcome, justification, reviewer) "
            "VALUES (%s,%s,%s,%s) RETURNING id",
            (row[0], outcome, justification.strip(), reviewer),
        )
    )
    _audit(
        conn,
        reviewer,
        "decisao_final_tecnica",
        "technical_review",
        rid,
        result_key_id=result_key_id,
        outcome=outcome,
    )
    return rid


def verify_action(
    conn: psycopg.Connection[Any], action_id: int, *, actor: str, effective: bool
) -> None:
    """Regista a verificação de eficácia de uma acção JÁ concluída (a eficácia avalia-se
    depois da conclusão, p. ex. na ronda seguinte). Só uma vez; o registo fica auditado."""
    row = conn.execute(
        "SELECT case_id, done_at, effective FROM case_action WHERE id=%s", (action_id,)
    ).fetchone()
    if row is None:
        raise RecordError(f"Acção {action_id} não existe")
    _open_status(conn, int(row[0]))
    if row[1] is None:
        raise RecordError(f"Acção {action_id} ainda não foi concluída")
    if row[2] is not None:
        raise RecordError(f"Acção {action_id} já tem a eficácia registada")
    conn.execute("UPDATE case_action SET effective=%s WHERE id=%s", (effective, action_id))
    _audit(
        conn,
        actor,
        "verificar_eficacia",
        "case_action",
        action_id,
        case_id=row[0],
        effective=effective,
    )


def close_case(conn: psycopg.Connection[Any], case_id: int, *, actor: str) -> None:
    """Fecha o caso se cumprir as regras de fecho (ver docstring do módulo)."""
    _open_status(conn, case_id)
    problems = closure_problems(conn, case_id)
    if problems:
        raise RecordError(f"Caso {case_id} não pode ser fechado: " + "; ".join(problems))
    conn.execute(
        "UPDATE investigation_case SET status='fechado', closed_at=now(), closed_by=%s WHERE id=%s",
        (actor, case_id),
    )
    category = _one(conn, "SELECT category FROM investigation_case WHERE id=%s", (case_id,))
    _audit(conn, actor, "fechar_caso", "investigation_case", case_id, category=category)


# ---------------------------------------------------------------------------------------------
# Pendentes
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class PendingResult:
    result_key_id: int
    scheme_code: str
    round_label: str
    sample_label: str
    analyte_code: int
    outcome: str
    justification: str


def pending_classification(
    conn: psycopg.Connection[Any], outcomes: Sequence[str] = PENDING_OUTCOMES
) -> list[PendingResult]:
    """Resultados com decisão vigente em ``outcomes`` e ainda sem caso associado."""
    rows = conn.execute(
        "SELECT d.result_key_id, s.code, d.round_label, d.sample_label, d.analyte_code, "
        "d.outcome, d.justification "
        "FROM v_decision_current d JOIN scheme s ON s.id = d.scheme_id "
        "WHERE d.outcome = ANY(%s) AND NOT EXISTS "
        "(SELECT 1 FROM case_result cr WHERE cr.result_key_id = d.result_key_id) "
        # Avaliação técnica já decidida como aceitável/não avaliável deixa de estar pendente.
        "AND NOT EXISTS (SELECT 1 FROM v_technical_review_current tr "
        "WHERE tr.decision_id = d.decision_id AND tr.final_outcome <> 'falha') "
        "ORDER BY s.code, d.round_label, d.analyte_code, d.sample_label",
        (list(outcomes),),
    ).fetchall()
    return [PendingResult(*r) for r in rows]
