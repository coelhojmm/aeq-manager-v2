"""Avaliação persistida: proveniência, idempotência, reavaliação e imutabilidade."""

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

CONFIG = Path(__file__).resolve().parents[3] / "config"
CRIT = CONFIG / "criterios_desempenho_2026-12-15.csv"
ETA = CONFIG / "eta" / "eta_limites_2026-12-15.csv"


def _import(conn: psycopg.Connection[Any], tmp_path: Path, peer_n: str = "25") -> None:
    page = _page("S-Chol", [("S001", "5.20", "5.30")])
    for b in page.blocks:
        assert b.peer is not None
        b.peer = b.peer.model_copy(update={"n_literal": peer_n})
    import_labquality_pdf(
        conn,
        _file(tmp_path, f"{peer_n}.pdf", peer_n.encode()),
        storage_dir=tmp_path,
        actor="t",
        report=_report([page]),
    )


def test_avalia_com_proveniencia(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _import(conn, tmp_path)
    out = evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    assert out.evaluated == 1 and out.outcomes == {"aceitavel": 1}
    row = conn.execute(
        "SELECT decision_group, bias_origin, sdi_origin, eta_pct, sdi_limit, outcome "
        "FROM v_decision_current"
    ).fetchone()
    assert row is not None
    assert row[0] == "peer" and row[1] == row[2] == "publicado"
    assert str(row[3]) == "9.0" and str(row[4]) == "3.0" and row[5] == "aceitavel"


def test_peer_pequeno_usa_todos_calculado(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _import(conn, tmp_path, peer_n="7")
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    row = conn.execute(
        "SELECT decision_group, bias_origin, sdi_origin, group_n FROM v_decision_current"
    ).fetchone()
    assert row == ("todos", "calculado", "calculado", 90)


def test_idempotente_e_reavaliacao_com_nova_tabela(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _import(conn, tmp_path)
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    again = evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    assert again.unchanged == 1 and again.evaluated == 0
    new_eta = tmp_path / "eta_limites_2099-01-01.csv"
    new_eta.write_text(
        ETA.read_text(encoding="utf-8").replace(
            "8 - Colesterol Total, ,1,9.0", "8 - Colesterol Total, ,1,8.0"
        ),
        encoding="utf-8",
    )
    out = evaluate_current(conn, criteria_path=CRIT, eta_path=new_eta, actor="t")
    assert out.superseded == 1 and out.evaluated == 1
    rows = conn.execute("SELECT eta_pct, is_current FROM decision ORDER BY id").fetchall()
    assert [(str(r[0]), r[1]) for r in rows] == [("9.0", False), ("8.0", True)]


def test_decisao_e_imutavel(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    _import(conn, tmp_path)
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("UPDATE decision SET outcome = 'falha'")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("DELETE FROM decision")


def test_resultado_censurado_ignora_metricas_publicadas(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    """'<0.50' com alvo 5.20: nunca se usa o limite como valor nem o D%/z publicado."""
    page = _page("S-Chol", [("S001", "5.20", "<0.50")])
    page.history[0] = page.history[0].model_copy(
        update={"diff_pct_literal": "1.0%", "z_literal": "0.10"}
    )
    import_labquality_pdf(
        conn,
        _file(tmp_path, "c.pdf", b"c"),
        storage_dir=tmp_path,
        actor="t",
        report=_report([page]),
    )
    evaluate_current(conn, criteria_path=CRIT, eta_path=ETA, actor="t")
    row = conn.execute(
        "SELECT outcome, bias_origin, bias_pct < 0, justification FROM v_decision_current"
    ).fetchone()
    assert row is not None
    assert row[0] == "falha" and row[2] is True
    assert row[1].startswith("calculado") and "censurado" in row[3]
