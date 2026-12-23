"""Testes de integração do serviço de importação (via única de escrita).

Usam relatórios Labquality SINTÉTICOS (objectos do extractor) e ficheiros fictícios, para não
depender de PDFs reais. O teste com PDFs reais está em test_importer_real.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
import pytest
from lq_synth import SCHEME
from lq_synth import make_file as _file
from lq_synth import page as _page
from lq_synth import report as _report

from aeq.extraction.labquality import Evidence, QualitativeTable
from aeq.services.importer import import_labquality_pdf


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


def test_linha_duplicada_conta_a_primeira(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    """Regra confirmada (AMH 25/1): em linhas repetidas da mesma amostra conta a primeira."""
    rep = _report([_page("S-Chol", [("S001", "5.20", "5.30"), ("S001", "5.20", "5.35")])])
    out = import_labquality_pdf(
        conn, _file(tmp_path, "a.pdf", b"A"), storage_dir=tmp_path, actor="t", report=rep
    )
    assert out.raw_rows == 2 and out.projected == 1 and out.not_projected == 1
    assert any("conta a primeira" in w for w in out.warnings)
    projected = conn.execute("SELECT value_numeric FROM result_version").fetchall()
    assert [str(r[0]) for r in projected] == ["5.30"]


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


def test_metadados_do_valor_alvo(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    """L2: média após exclusão ±3SD, u = SEM; u < 0,3·SD → incerteza desprezável."""
    page = _page("S-Chol", [("S001", "5.20", "5.30")])
    for b in page.blocks:
        assert b.peer is not None
        b.peer = b.peer.model_copy(update={"sem_literal": "0.02", "sd_literal": "0.10"})
    import_labquality_pdf(
        conn,
        _file(tmp_path, "m.pdf", b"M"),
        storage_dir=tmp_path,
        actor="t",
        report=_report([page]),
    )
    row = conn.execute(
        "SELECT target_assignment, target_u, target_traceability, commutability, "
        "target_u_negligible FROM result_version WHERE is_current"
    ).fetchone()
    assert row is not None
    assert row[0] == "media_apos_exclusao_3sd" and str(row[1]) == "0.02"
    assert row[2:] == ("nao_rastreavel", "desconhecida", True)


def test_sd_censurado_nao_conclui_sobre_incerteza(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    page = _page("S-Chol", [("S001", "5.20", "5.30")])
    for b in page.blocks:
        assert b.peer is not None
        b.peer = b.peer.model_copy(update={"sem_literal": "0.02", "sd_literal": "<0.1"})
    import_labquality_pdf(
        conn,
        _file(tmp_path, "n.pdf", b"N"),
        storage_dir=tmp_path,
        actor="t",
        report=_report([page]),
    )
    row = conn.execute("SELECT target_u_negligible FROM result_version WHERE is_current")
    assert row.fetchone() == (None,)


def test_lpa_nmol_vai_para_programa_de_destino(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    """Lp(a) em nmol/L vem no relatório do L2 mas fica no L2.1 (decisão de 21/12/2026)."""
    from aeq.services import catalog

    prov = catalog.ensure_provider(conn)
    l21 = catalog.ensure_scheme(conn, prov, "L2.1", "Lipoprotein a")
    rep = _report(
        [
            _page("S-Chol", [("S001", "5.20", "5.30")]),
            _page("Lipoprotein (a), nmol/L", [("S003", "40.84", "25.10")], page_no=2),
        ]
    )
    out = import_labquality_pdf(
        conn, _file(tmp_path, "a.pdf", b"A"), storage_dir=tmp_path, actor="t", report=rep
    )
    assert out.new_versions == 2 and not [w for w in out.warnings if "sem mapeamento" in w]
    rows = conn.execute(
        "SELECT s.code, rk.analyte_code FROM result_key rk JOIN scheme s ON s.id = rk.scheme_id "
        "ORDER BY rk.analyte_code"
    ).fetchall()
    assert rows == [("L2", 8), ("L2.1", 233)]
    doc = conn.execute("SELECT s.code FROM document d JOIN scheme s ON s.id = d.scheme_id")
    assert doc.fetchone() == ("L2",)  # o documento fica no programa do relatório
    mapped = conn.execute(
        "SELECT analyte_code FROM analyte_mapping WHERE scheme_id = %s", (l21,)
    ).fetchall()
    assert mapped == [(233,)]


def test_programa_de_destino_inexistente_recusa(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    rep = _report([_page("Lipoprotein (a), nmol/L", [("S003", "40.84", "25.10")])])
    with pytest.raises(ValueError, match=r"L2\.1"):
        import_labquality_pdf(
            conn, _file(tmp_path, "a.pdf", b"A"), storage_dir=tmp_path, actor="t", report=rep
        )


def _qualitative(sample: str, result: str | None) -> QualitativeTable:
    return QualitativeTable(
        sample_label=sample,
        result_literal=result,
        method_literal="Peer",
        accepted=["Negative"],
        peer_counts={"Negative": "39", "Total": "40"},
        all_counts={"Negative": "76", "Total": "77"},
        evidence=Evidence(page=1, bbox=(1.0, 2.0, 3.0, 4.0)),
    )


def test_qualitativos_ficam_no_raw(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    """Amostra só qualitativa: linha própria no RAW, com aviso, sem resultado projectado."""
    pg = _page("S-Chol", [("S002", "5.20", "5.30")])
    pg.qualitative = [_qualitative("S001", "Negative"), _qualitative("S002", "Positive")]
    out = import_labquality_pdf(
        conn, _file(tmp_path, "q.pdf", b"Q"), storage_dir=tmp_path, actor="t", report=_report([pg])
    )
    assert (out.raw_rows, out.projected, out.not_projected) == (2, 1, 1)
    assert "S001: só resultado qualitativo (Negative)" in out.warnings[0]
    rows = conn.execute(
        "SELECT sample_label, result_literal, metrics_literal->'qualitative'->>'result' "
        "FROM raw_result ORDER BY sample_label"
    ).fetchall()
    assert rows == [("S001", "Negative", "Negative"), ("S002", "5.30", "Positive")]
    assert _count(conn, "v_result_current") == 1
