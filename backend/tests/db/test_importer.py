"""Testes de integração do serviço de importação (via única de escrita).

Usam relatórios Labquality SINTÉTICOS (objectos do extractor) e ficheiros fictícios, para não
depender de PDFs reais. O teste com PDFs reais está em test_importer_real.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
import pytest

from aeq.extraction.labquality import (
    AnalytePage,
    Evidence,
    GroupStats,
    HistoryRow,
    LabqualityReport,
    SampleBlock,
)
from aeq.services.importer import import_labquality_pdf

SCHEME = "Lipids and lipoproteins"  # → L2 em config/labquality_scheme_map.csv


def _stats(label: str, x: str, n: str) -> GroupStats:
    return GroupStats(
        label=label,
        x_literal=x,
        sd_literal="0.1",
        sem_literal=None,
        cv_literal="2.0",
        n_literal=n,
        unit_literal="mmol/l",
        evidence=Evidence(page=1),
    )


def _page(analyte: str, rows: list[tuple[str, str, str]], page_no: int = 1) -> AnalytePage:
    blocks = [
        SampleBlock(
            position=i,
            sample_label=s,
            mapping="valor_alvo",
            peer=_stats("Peer", t, "25"),
            all_methods=_stats("All methods", t, "90"),
        )
        for i, (s, t, _) in enumerate(rows)
    ]
    history = [
        HistoryRow(
            round_label="25/1",
            sample_label=s,
            target_literal=t,
            result_literal=r,
            diff_pct_literal="1.0%",
            z_literal="0.50",
            is_current_round=True,
            evidence=Evidence(page=page_no, bbox=(1.0, 2.0, 3.0, 4.0)),
        )
        for s, t, r in rows
    ]
    return AnalytePage(
        page=page_no,
        analyte_literal=analyte,
        instrument_literal="X",
        blocks=blocks,
        history=history,
    )


def _report(pages: list[AnalytePage]) -> LabqualityReport:
    return LabqualityReport(
        source_name="sint.pdf",
        scheme_literal=SCHEME,
        month_literal="Jan",
        round_number=1,
        year=2025,
        current_round_label="25/1",
        lab_id_literal=None,
        pages=pages,
    )


def _file(tmp_path: Path, name: str, content: bytes) -> Path:
    p = tmp_path / name
    p.write_bytes(content)
    return p


def _count(conn: psycopg.Connection[Any], table: str) -> int:
    row = conn.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])


def test_importa_e_projecta(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    rep = _report([_page("S-Chol", [("S001", "5.20", "5.30"), ("S002", "3.10", "3.05")])])
    out = import_labquality_pdf(
        conn, _file(tmp_path, "a.pdf", b"A"), storage_dir=tmp_path / "s", actor="teste", report=rep
    )
    assert out.status == "importado" and out.raw_rows == 2 and out.new_versions == 2
    rows = conn.execute(
        "SELECT analyte_code, sample_label, value_numeric, value_decimals, target_numeric, "
        "n_participants FROM v_result_current ORDER BY sample_label"
    ).fetchall()
    assert [r[0] for r in rows] == [8, 8]  # S-Chol → Edeia 8
    assert str(rows[0][2]) == "5.30" and rows[0][3] == 2  # zeros finais preservados (I5)
    assert rows[0][5] == 25
    assert (tmp_path / "s").rglob("*.pdf")  # PDF guardado
    assert _count(conn, "audit_log") == 1


def test_mesmo_ficheiro_e_duplicado(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    rep = _report([_page("S-Chol", [("S001", "5.20", "5.30")])])
    f = _file(tmp_path, "a.pdf", b"A")
    import_labquality_pdf(conn, f, storage_dir=tmp_path, actor="t", report=rep)
    before = _count(conn, "raw_result")
    again = import_labquality_pdf(conn, f, storage_dir=tmp_path, actor="t", report=rep)
    assert again.status == "duplicado"
    assert _count(conn, "raw_result") == before and _count(conn, "document") == 1


def test_reimportacao_igual_nao_cria_versao(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    rep = _report([_page("S-Chol", [("S001", "5.20", "5.30")])])
    import_labquality_pdf(
        conn, _file(tmp_path, "a.pdf", b"A"), storage_dir=tmp_path, actor="t", report=rep
    )
    out = import_labquality_pdf(
        conn, _file(tmp_path, "b.pdf", b"B"), storage_dir=tmp_path, actor="t", report=rep
    )
    assert out.status == "importado" and out.unchanged == 1 and out.new_versions == 0
    assert _count(conn, "result_version") == 1


def test_reimportacao_diferente_cria_versao_e_evento(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    import_labquality_pdf(
        conn,
        _file(tmp_path, "a.pdf", b"A"),
        storage_dir=tmp_path,
        actor="t",
        report=_report([_page("S-Chol", [("S001", "5.20", "5.30")])]),
    )
    out = import_labquality_pdf(
        conn,
        _file(tmp_path, "b.pdf", b"B"),
        storage_dir=tmp_path,
        actor="t",
        report=_report([_page("S-Chol", [("S001", "5.20", "5.40")])]),
    )
    assert out.new_versions == 1
    rows = conn.execute(
        "SELECT version_no, is_current, value_numeric FROM result_version ORDER BY version_no"
    ).fetchall()
    assert [(r[0], r[1], str(r[2])) for r in rows] == [(1, False, "5.30"), (2, True, "5.40")]
    ev = conn.execute("SELECT kind, author FROM correction_event").fetchall()
    assert ev == [("reimportacao", "t")]


def test_fora_do_core_fica_so_no_raw(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    rep = _report(
        [
            _page("S-LipoA2", [("S001", "0.30", "0.31")]),
            _page("Analito desconhecido", [("S001", "1", "1")], page_no=2),
        ]
    )
    out = import_labquality_pdf(
        conn, _file(tmp_path, "a.pdf", b"A"), storage_dir=tmp_path, actor="t", report=rep
    )
    assert out.raw_rows == 2 and out.outside_core == 2 and out.projected == 0
    assert any("sem mapeamento" in w for w in out.warnings)
    assert _count(conn, "result_key") == 0


def test_linha_duplicada_nao_e_projectada(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    rep = _report([_page("S-Chol", [("S001", "5.20", "5.30"), ("S001", "5.20", "5.35")])])
    out = import_labquality_pdf(
        conn, _file(tmp_path, "a.pdf", b"A"), storage_dir=tmp_path, actor="t", report=rep
    )
    assert out.raw_rows == 2 and out.projected == 1 and out.not_projected == 1
    assert any("réplica" in w for w in out.warnings)


def test_resultado_ausente_nao_e_zero(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    rep = _report([_page("S-Chol", [("S001", "5.20", "-")])])
    import_labquality_pdf(
        conn, _file(tmp_path, "a.pdf", b"A"), storage_dir=tmp_path, actor="t", report=rep
    )
    row = conn.execute("SELECT status, value_kind, value_numeric FROM v_result_current").fetchone()
    assert row == ("nao_submetida", "ausente", None)


def test_mapeamento_divergente_nao_escreve_nada(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    pid = conn.execute(
        "INSERT INTO provider (code, name) VALUES ('LABQUALITY', 'Labquality') RETURNING id"
    ).fetchone()[0]  # type: ignore[index]
    sid = conn.execute(
        "INSERT INTO scheme (provider_id, code, name) VALUES (%s, 'L2', %s) RETURNING id",
        (pid, SCHEME),
    ).fetchone()[0]  # type: ignore[index]
    conn.execute("INSERT INTO analyte (code, name) VALUES (999, 'outro')")
    conn.execute(
        "INSERT INTO analyte_mapping (scheme_id, provider_name, analyte_code) "
        "VALUES (%s, 'S-Chol', 999)",
        (sid,),
    )
    with pytest.raises(ValueError, match="divergente"):
        import_labquality_pdf(
            conn,
            _file(tmp_path, "a.pdf", b"A"),
            storage_dir=tmp_path,
            actor="t",
            report=_report([_page("S-Chol", [("S001", "5.20", "5.30")])]),
        )
    assert _count(conn, "document") == 0 and _count(conn, "raw_result") == 0
