"""Relatórios Labquality sintéticos para testes (sem PDFs reais)."""

from __future__ import annotations

from pathlib import Path

from aeq.extraction.labquality import (
    AnalytePage,
    Evidence,
    GroupStats,
    HistoryRow,
    LabqualityReport,
    SampleBlock,
)

SCHEME = "Lipids and lipoproteins"  # → L2 em config/labquality_scheme_map.csv


def stats(label: str, x: str, n: str) -> GroupStats:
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


def page(analyte: str, rows: list[tuple[str, str, str]], page_no: int = 1) -> AnalytePage:
    blocks = [
        SampleBlock(
            position=i,
            sample_label=s,
            mapping="valor_alvo",
            peer=stats("Peer", t, "25"),
            all_methods=stats("All methods", t, "90"),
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


def report(pages: list[AnalytePage]) -> LabqualityReport:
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


def make_file(tmp_path: Path, name: str, content: bytes) -> Path:
    p = tmp_path / name
    p.write_bytes(content)
    return p
