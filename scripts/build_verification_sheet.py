"""Gera uma folha Excel de verificação a partir de PDFs Labquality.

Uso:
    uv run python scripts/build_verification_sheet.py SAIDA.xlsx PDF1 [PDF2 ...]

Para cada amostra da ronda actual: valores extraídos (literais), página do PDF, e a
verificação automática de coerência de diff% e z-score com os valores publicados.
O responsável só confirma ("Correcto") ou corrige cada linha contra o PDF.
"""

from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from aeq.domain.metrics import MetricId, ReconciliationStatus, reconcile
from aeq.domain.values import ValueParseError, parse_reported_value
from aeq.extraction.labquality import HistoryRow, LabqualityReport, parse_pdf

FONT = "Arial"
HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")  # células a preencher pelo revisor
WARN_FILL = PatternFill("solid", fgColor="F9DCA4")
BAD_FILL = PatternFill("solid", fgColor="F9BEBE")
OK_FILL = PatternFill("solid", fgColor="CAECC8")

# Sugestões de código interno só para os pares protegidos (a confirmar pelo responsável).
CODE_SUGGESTIONS = {"hCG total": "185", "hCG free ß subunit": "3784"}


def _strip_pct(text: str | None) -> str | None:
    return None if text is None else text.replace("%", "").strip()


def _check(metric: MetricId, published: str | None, **inputs: str | None) -> str:
    """Devolve 'coerente', 'incoerente' ou 'não verificável (motivo)'."""
    try:
        pub = parse_reported_value(published)
        parsed = {k: parse_reported_value(v) for k, v in inputs.items()}
    except ValueParseError as exc:
        return f"não verificável ({exc})"
    if not pub.is_exact_number:
        return "não verificável (sem valor publicado)"
    rec = reconcile(metric, pub, **parsed)
    if rec.status is ReconciliationStatus.NOT_VERIFIABLE:
        return f"não verificável ({rec.reason})"
    return rec.status.value


def _rows(report: LabqualityReport) -> list[list[object]]:
    out: list[list[object]] = []
    for page in report.pages:
        current: dict[str, list[HistoryRow]] = {}
        for hr in page.history:
            if hr.is_current_round:
                current.setdefault(hr.sample_label, []).append(hr)
        blocks = {b.sample_label: b for b in page.blocks if b.sample_label}
        pairs: list[tuple[str, HistoryRow | None, int]] = []
        for sample in sorted(set(current) | set(blocks)):
            hist_rows = current.get(sample) or [None]
            pairs.extend((sample, hr, len(hist_rows)) for hr in hist_rows)
        for sample, h, n_dup in pairs:
            b = blocks.get(sample)
            peer = b.peer if b else None
            target = h.target_literal if h else (peer.x_literal if peer else None)
            result = h.result_literal if h else None
            diff = h.diff_pct_literal if h else None
            z = h.z_literal if h else None
            sd = peer.sd_literal if peer else None
            notes = []
            if n_dup > 1:
                notes.append(
                    f"{n_dup} linhas para esta amostra na ronda actual (réplica?): confirmar"
                )
            if b and b.mapping == "ordem":
                notes.append("amostra associada ao grupo pela ordem: confirmar")
            if b is None:
                notes.append("sem bloco de estatística do grupo")
            if h is None:
                notes.append("sem linha no histórico da ronda")
            if peer and peer.x_literal not in (None, "-") and target != peer.x_literal:
                notes.append(f"alvo do histórico ({target}) ≠ alvo do grupo ({peer.x_literal})")
            out.append(
                [
                    report.scheme_literal,
                    report.current_round_label,
                    report.source_name,
                    page.page,
                    page.analyte_literal,
                    page.instrument_literal,
                    sample,
                    peer.unit_literal if peer else None,
                    peer.label if peer else None,
                    peer.n_literal if peer else None,
                    target,
                    sd,
                    result,
                    diff,
                    z,
                    "sim" if (b and b.outlier_flag) else "",
                    _check(MetricId.PERCENT_DIFFERENCE, _strip_pct(diff), x=result, X=target),
                    _check(MetricId.SDI, z, x=result, peer_mean=target, peer_sd=sd),
                    "; ".join(notes + page.warnings),
                ]
            )
    return out


HEADERS = [
    ("Programa", 22),
    ("Ronda", 7),
    ("Ficheiro", 30),
    ("Pág.", 6),
    ("Analito (PDF)", 24),
    ("Equipamento", 12),
    ("Amostra", 9),
    ("Unidade", 9),
    ("Grupo do método", 32),
    ("n grupo", 8),
    ("Alvo (x)", 10),
    ("SD grupo", 9),
    ("Resultado lab", 12),
    ("diff% publicado", 11),
    ("z publicado", 10),
    ("Marcado outlier", 9),
    ("Verificação diff%", 16),
    ("Verificação z (SD do grupo)", 22),
    ("Avisos da extracção", 40),
    ("CONFIRMAÇÃO", 14),
    ("Valor correcto (se errado)", 18),
    ("Observações", 30),
]


def _style_header(ws, headers: list[tuple[str, int]]) -> None:
    for i, (name, width) in enumerate(headers, start=1):
        c = ws.cell(row=1, column=i, value=name)
        c.font = Font(name=FONT, bold=True, color="FFFFFF")
        c.fill = HEAD_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "H2"
    ws.row_dimensions[1].height = 42


def build(out: Path, pdfs: list[Path]) -> dict[str, int]:
    reports = [parse_pdf(p) for p in pdfs]
    wb = Workbook()

    # --- Instruções ---------------------------------------------------------------------
    ins = wb.active
    ins.title = "Instruções"
    lines = [
        ("Folha de verificação — extracção automática de relatórios Labquality", True),
        ("", False),
        ("O que fazer: na folha «Verificar», compare cada linha com o PDF (coluna Pág.).", False),
        ("Na coluna CONFIRMAÇÃO (amarela) escolha «Correcto» ou «Corrigir».", False),
        (
            "Se escolher «Corrigir», escreva o valor certo e o campo em causa em «Valor correcto».",
            False,
        ),
        ("Na folha «Analitos», preencha o código interno (Edeia) de cada analito.", False),
        ("", False),
        (
            "Exemplo de linha corrigida: CONFIRMAÇÃO = Corrigir; Valor correcto = 'Resultado lab = 3.34'.",
            False,
        ),
        ("", False),
        ("Como ler as colunas de verificação (cálculo automático, sem IA):", True),
        (
            "coerente — o diff% ou z publicado bate certo com o alvo e o resultado, dentro do arredondamento impresso.",
            False,
        ),
        (
            "incoerente — não bate certo: possível erro de extracção ou de associação de amostra. Verificar com atenção.",
            False,
        ),
        ("não verificável — falta um elemento (ex.: SD impresso como '<0.1', alvo '-').", False),
        (
            "O z-score da Labquality foi verificado como (resultado − alvo) / SD do grupo do método.",
            False,
        ),
        ("", False),
        (
            "Os valores são copiados literalmente do PDF (ponto decimal, zeros finais preservados).",
            False,
        ),
        (
            "Nenhuma linha é classificada como falha: os critérios de aceitação ainda não foram definidos.",
            False,
        ),
    ]
    for r, (text, bold) in enumerate(lines, start=1):
        c = ins.cell(row=r, column=1, value=text)
        c.font = Font(name=FONT, bold=bold, size=12 if r == 1 else 10)
    ins.column_dimensions["A"].width = 110

    # --- Verificar ----------------------------------------------------------------------
    ws = wb.create_sheet("Verificar")
    _style_header(ws, HEADERS)
    dv = DataValidation(type="list", formula1='"Correcto,Corrigir"', allow_blank=True)
    ws.add_data_validation(dv)
    rows = [row for rep in reports for row in _rows(rep)]
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.font = Font(name=FONT, size=10)
            if 11 <= c <= 15:
                cell.number_format = "@"  # literal: não deixar o Excel converter
        for c in (17, 18):
            cell = ws.cell(row=r, column=c)
            v = str(cell.value or "")
            cell.fill = OK_FILL if v == "coerente" else BAD_FILL if v == "incoerente" else WARN_FILL
        if row[18]:
            ws.cell(row=r, column=19).fill = WARN_FILL
        for c in (20, 21, 22):
            ws.cell(row=r, column=c).fill = INPUT_FILL
            ws.cell(row=r, column=c).font = Font(name=FONT, size=10, color="0000FF")
        dv.add(f"T{r}")
    last = len(rows) + 1
    ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{last}"
    ws.cell(row=1, column=20).comment = Comment(
        "Escolher Correcto ou Corrigir após comparar com o PDF.", "AEQ Manager"
    )

    # --- Analitos -----------------------------------------------------------------------
    an = wb.create_sheet("Analitos")
    an_headers = [
        ("Programa", 30),
        ("Analito (PDF)", 32),
        ("Equipamento", 14),
        ("Código interno (Edeia)", 20),
        ("Nota", 50),
    ]
    _style_header(an, an_headers)
    an.freeze_panes = "A2"
    seen: dict[tuple[str, str, str], None] = {}
    for rep in reports:
        for p in rep.pages:
            seen.setdefault(
                (rep.scheme_literal, p.analyte_literal, p.instrument_literal or ""), None
            )
    for r, (scheme, analyte, instr) in enumerate(sorted(seen), start=2):
        suggestion = CODE_SUGGESTIONS.get(analyte)
        values = [
            scheme,
            analyte,
            instr,
            suggestion,
            "Sugestão a confirmar: 185 = beta-hCG total, 3784 = livre; nunca fundir"
            if suggestion
            else "",
        ]
        for c, v in enumerate(values, start=1):
            cell = an.cell(row=r, column=c, value=v)
            cell.font = Font(name=FONT, size=10, color="0000FF" if c == 4 else "000000")
        an.cell(row=r, column=4).fill = INPUT_FILL
        an.cell(row=r, column=4).number_format = "@"

    # --- Resumo (fórmulas) --------------------------------------------------------------
    rs = wb.create_sheet("Resumo", 1)
    rs.column_dimensions["A"].width = 42
    rs.column_dimensions["B"].width = 12
    summary = [
        ("Linhas a verificar (amostra × analito × ronda)", f"=COUNTA(Verificar!G2:G{last})"),
        ("Confirmadas como correctas", f'=COUNTIF(Verificar!T2:T{last},"Correcto")'),
        ("Marcadas para corrigir", f'=COUNTIF(Verificar!T2:T{last},"Corrigir")'),
        ("Por verificar", "=B2-B3-B4"),
        ("diff% coerente", f'=COUNTIF(Verificar!Q2:Q{last},"coerente")'),
        ("diff% incoerente", f'=COUNTIF(Verificar!Q2:Q{last},"incoerente")'),
        ("z coerente", f'=COUNTIF(Verificar!R2:R{last},"coerente")'),
        ("z incoerente", f'=COUNTIF(Verificar!R2:R{last},"incoerente")'),
        ("z não verificável", f'=COUNTIF(Verificar!R2:R{last},"não verificável*")'),
    ]
    rs.cell(row=1, column=1, value="Indicador").font = Font(name=FONT, bold=True)
    rs.cell(row=1, column=2, value="Valor").font = Font(name=FONT, bold=True)
    for r, (label, formula) in enumerate(summary, start=2):
        rs.cell(row=r, column=1, value=label).font = Font(name=FONT, size=10)
        rs.cell(row=r, column=2, value=formula).font = Font(name=FONT, size=10)

    # --- Histórico ----------------------------------------------------------------------
    hs = wb.create_sheet("Histórico")
    h_headers = [
        ("Programa", 22),
        ("Relatório (ronda)", 10),
        ("Pág.", 6),
        ("Analito (PDF)", 24),
        ("Equipamento", 12),
        ("Ronda", 8),
        ("Amostra", 9),
        ("Alvo (x)", 10),
        ("Resultado lab", 12),
        ("diff%", 10),
        ("z", 8),
    ]
    _style_header(hs, h_headers)
    hs.freeze_panes = "A2"
    r = 2
    for rep in reports:
        for p in rep.pages:
            for h in p.history:
                vals = [
                    rep.scheme_literal,
                    rep.current_round_label,
                    p.page,
                    p.analyte_literal,
                    p.instrument_literal,
                    h.round_label,
                    h.sample_label,
                    h.target_literal,
                    h.result_literal,
                    h.diff_pct_literal,
                    h.z_literal,
                ]
                for c, v in enumerate(vals, start=1):
                    cell = hs.cell(row=r, column=c, value=v)
                    cell.font = Font(name=FONT, size=10)
                    if c >= 8:
                        cell.number_format = "@"
                r += 1

    wb.save(out)
    return {
        "linhas": len(rows),
        "incoerentes_d": sum(1 for x in rows if x[16] == "incoerente"),
        "incoerentes_z": sum(1 for x in rows if x[17] == "incoerente"),
        "historico": r - 2,
        "analitos": len(seen),
    }


if __name__ == "__main__":
    out_path = Path(sys.argv[1])
    print(build(out_path, [Path(p) for p in sys.argv[2:]]))
