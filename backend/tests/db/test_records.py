"""Fatia C: comentários, ocorrências de ensaio, casos, acções e pendentes de classificação."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
import pytest
from lq_synth import make_file as _file
from lq_synth import page as _page
from lq_synth import report as _report

from aeq.services.evaluator import evaluate_current
from aeq.services.importer import import_labquality_pdf
from aeq.services.records import (
    RecordError,
    add_action,
    add_result_comment,
    close_case,
    complete_action,
    open_case,
    pending_classification,
    record_round_event,
    update_case,
)

CONFIG = Path(__file__).resolve().parents[3] / "config"
CRIT = CONFIG / "criterios_desempenho_2026-12-15.csv"
ETA = CONFIG / "eta" / "eta_limites_2026-12-15.csv"
ANALYTICAL = "analítica/metodológica"
ADMIN = "administrativa/processual"


def _failing_result(conn: psycopg.Connection[Any], tmp_path: Path) -> int:
    """Importa um colesterol com BIAS 20 % e z 4,0 (falha pelo critério) e avalia-o."""
    page = _page("S-Chol", [("S001", "5.00", "6.00")])
    page.history = [
        h.model_copy(update={"diff_pct_literal": "20.0%", "z_literal": "4.00"})
        for h in page.history
    ]
    import_labquality_pdf(
        conn,
        _file(tmp_path, "f.pdf", b"f"),
        storage_dir=tmp_path,
        actor="t",
        report=_report([page]),
    )
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    rk = conn.execute("SELECT result_key_id, outcome FROM v_decision_current").fetchone()
    assert rk is not None and rk[1] == "falha"
    return int(rk[0])


def test_comentario_substituido_mantem_historico(
    conn: psycopg.Connection[Any], seed: dict[str, int]
) -> None:
    c1 = add_result_comment(conn, result_key_id=seed["key"], text="Primeira nota", author="JC")
    c2 = add_result_comment(
        conn, result_key_id=seed["key"], text="Nota corrigida", author="JC", supersedes_id=c1
    )
    current = conn.execute("SELECT id FROM v_result_comment_current").fetchall()
    assert current == [(c2,)]
    assert conn.execute("SELECT count(*) FROM result_comment").fetchone() == (2,)
    with pytest.raises(RecordError, match="já foi substituído"):
        add_result_comment(
            conn, result_key_id=seed["key"], text="Outra", author="JC", supersedes_id=c1
        )
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("UPDATE result_comment SET text='x' WHERE id=%s", (c2,))
    assert conn.execute("SELECT count(*) FROM audit_log WHERE action='comentar'").fetchone() == (2,)


def test_ocorrencia_de_ensaio(conn: psycopg.Connection[Any], seed: dict[str, int]) -> None:
    with pytest.raises(RecordError, match="analitos"):
        record_round_event(
            conn,
            scheme_id=seed["scheme"],
            round_label="2026-1",
            kind="transporte",
            effect="excluir_analitos",
            text="Gelo derretido",
            author="JC",
        )
    eid = record_round_event(
        conn,
        scheme_id=seed["scheme"],
        round_label="2026-1",
        kind="transporte",
        effect="excluir_analitos",
        analyte_codes=[1, 1],
        text="Gelo derretido na recepção",
        author="JC",
    )
    assert conn.execute("SELECT analyte_codes FROM round_event WHERE id=%s", (eid,)).fetchone() == (
        [1],
    )
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("DELETE FROM round_event WHERE id=%s", (eid,))


def test_falha_administrativa_sem_resultado(
    conn: psycopg.Connection[Any], seed: dict[str, int]
) -> None:
    """Não submissão: caso ligado ao ensaio, sem resultado, fechado como administrativo."""
    cid = open_case(
        conn,
        author="JC",
        description="Resultados não enviados no prazo",
        scheme_id=seed["scheme"],
        round_label="2026-1",
        category=ADMIN,
        subcategory="não submissão (esquecimento no envio)",
    )
    with pytest.raises(RecordError, match="causa provável"):
        close_case(conn, cid, actor="JC")
    update_case(conn, cid, actor="JC", root_cause="Prazo não registado no calendário")
    close_case(conn, cid, actor="JC")
    hist = conn.execute(
        "SELECT operation, snapshot->>'status' FROM case_history WHERE case_id=%s ORDER BY id",
        (cid,),
    ).fetchall()
    assert hist == [("INSERT", "aberto"), ("UPDATE", "aberto"), ("UPDATE", "fechado")]
    with pytest.raises(RecordError, match="fechado"):
        update_case(conn, cid, actor="JC", owner="X")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("UPDATE investigation_case SET owner='X' WHERE id=%s", (cid,))


def test_caso_exige_ligacao(conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(RecordError, match="ligado"):
        open_case(conn, author="JC", description="Sem ligação")


def test_caso_analitico_regras_de_fecho_e_pendentes(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    rk = _failing_result(conn, tmp_path)
    pend = pending_classification(conn)
    assert [(p.result_key_id, p.outcome, p.scheme_code) for p in pend] == [(rk, "falha", "L2")]

    cid = open_case(
        conn, author="JC", description="Colesterol S001 fora do critério", result_key_ids=[rk]
    )
    assert pending_classification(conn) == []

    update_case(
        conn,
        cid,
        actor="JC",
        status="em_investigacao",
        category=ANALYTICAL,
        subcategory="calibração",
        root_cause="Deriva da calibração do lote X",
    )
    with pytest.raises(RecordError) as exc:
        close_case(conn, cid, actor="JC")
    assert "impacto" in str(exc.value) and "correctiva" in str(exc.value)

    aid = add_action(conn, cid, actor="JC", kind="correctiva", description="Recalibrar", owner="JC")
    update_case(conn, cid, actor="JC", patient_impact="CIQ dentro dos limites; sem impacto")
    with pytest.raises(RecordError, match="correctiva"):
        close_case(conn, cid, actor="JC")
    complete_action(conn, aid, actor="JC", effective=True)
    close_case(conn, cid, actor="JC")

    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("UPDATE case_action SET effective=false WHERE id=%s", (aid,))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("DELETE FROM investigation_case WHERE id=%s", (cid,))
