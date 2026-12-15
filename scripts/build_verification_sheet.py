"""Gera uma folha Excel de verificação a partir de PDFs Labquality.

Uso:
    uv run python scripts/build_verification_sheet.py SAIDA.xlsx PDF1 [PDF2 ...]

Para cada amostra da ronda actual: valores extraídos (literais), página do PDF, e a
verificação automática de coerência de diff% e z-score com os valores publicados.
O responsável só confirma ("Correcto") ou corrige cada linha contra o PDF.
"""

from __future__ import annotations

import csv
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

MAP_FILE = Path(__file__).resolve().parents[1] / "config" / "labquality_analyte_map.csv"


def load_map() -> dict[str, dict[str, str]]:
    with MAP_FILE.open(encoding="utf-8") as f:
        return {r["analito_labquality"]: r for r in csv.DictReader(f)}


def load_edeia(path: Path | None) -> dict[str, str]:
    """Código Edeia → nome, a partir da listagem de análises activas do CORE (opcional)."""
    if path is None:
        return {}
    from openpyxl import load_workbook

    ws = load_workbook(path, read_only=True).worksheets[0]
    rows = ws.iter_rows(values_only=True)
    next(rows)
    return {str(r[0]): str(r[2]) for r in rows if r[0] is not None}


ANALYTE_MAP: dict[str, dict[str, str]] = {}
EDEIA: dict[str, str] = {}


def _organizer_assessment(target: str | None, n: str | None, z: str | None) -> str:
    if target in (None, "-"):
        return "sem avaliação (sem valor-alvo)"
    if z in (None, "-"):
        return "sem z publicado (só diff%)"
    try:
        n_int = int(n) if n is not None else None
    except ValueError:
        n_int = None
    if n_int is not None and n_int < 4:
        return f"avaliado — grupo pequeno (n={n_int}), interpretar com cautela"
    return "avaliado"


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
            allm = b.all_methods if b else None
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
                    ANALYTE_MAP.get(page.analyte_literal, {}).get("codigo_edeia") or "",
                    EDEIA.get(
                        ANALYTE_MAP.get(page.analyte_literal, {}).get("codigo_edeia") or "", ""
                    ),
                    page.instrument_literal,
                    sample,
                    peer.unit_literal if peer else None,
                    peer.label if peer else None,
                    peer.n_literal if peer else None,
                    target,
                    sd,
                    allm.n_literal if allm else None,
                    allm.x_literal if allm else None,
                    allm.sd_literal if allm else None,
                    allm.cv_literal if allm else None,
                    result,
                    diff,
                    z,
                    "sim" if (b and b.outlier_flag) else "",
                    _organizer_assessment(target, peer.n_literal if peer else None, z),
                    _check(MetricId.PERCENT_DIFFERENCE, _strip_pct(diff), x=result, X=target),
                    _check(MetricId.SDI, z, x=result, peer_mean=target, peer_sd=sd),
                    "; ".join(notes + page.warnings),
                ]
            )
    return out


HEADERS: list[tuple[str, int]] = [
    ("Programa", 22),
    ("Ronda", 7),
    ("Ficheiro", 30),
    ("Pág.", 6),
    ("Analito (PDF)", 24),
    ("Código Edeia", 9),
    ("Análise Edeia", 26),
    ("Equipamento", 12),
    ("Amostra", 9),
    ("Unidade", 9),
    ("Grupo do método", 32),
    ("n grupo", 8),
    ("Alvo (x)", 10),
    ("SD grupo", 9),
    ("n todos", 8),
    ("Média todos", 10),
    ("SD todos", 9),
    ("CV% todos", 9),
    ("Resultado lab", 12),
    ("diff% publicado", 11),
    ("z publicado", 10),
    ("Marcado outlier", 9),
    ("Avaliação do organizador", 22),
    ("Verificação diff%", 16),
    ("Verificação z (SD do grupo)", 22),
    ("Avisos da extracção", 40),
    ("CONFIRMAÇÃO", 14),
    ("Valor correcto (se errado)", 18),
    ("Observações", 30),
]
COL = {name: i for i, (name, _) in enumerate(HEADERS, start=1)}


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
        (
            "Na folha «Analitos», confirme (Sim/Não) o código Edeia proposto para cada analito.",
            False,
        ),
        (
            "A folha «Fora do CORE» lista os analitos sem código na listagem CORE: não são analisados.",
            False,
        ),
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
            "O z-score usado é SEMPRE o publicado pela Labquality (tabela no fim da página). O SD só serve para o verificar: z = (resultado − alvo) / SD do grupo. Quando o SD vem como '<0.1', a verificação é parcial: confirma-se o sinal e que |z| é pelo menos o mínimo possível.",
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

    # --- Verificar (CORE) e Fora do CORE -----------------------------------------------
    all_rows = [row for rep in reports for row in _rows(rep)]
    code_i = COL["Código Edeia"] - 1
    analyte_i = COL["Analito (PDF)"] - 1
    core_rows = [r for r in all_rows if r[code_i]]
    other_rows = [r for r in all_rows if not r[code_i]]
    unmapped = sorted({r[analyte_i] for r in other_rows if r[analyte_i] not in ANALYTE_MAP})

    def fill_sheet(ws, rows: list[list[object]], with_input: bool) -> int:
        _style_header(ws, HEADERS)
        dv = DataValidation(type="list", formula1='"Correcto,Corrigir"', allow_blank=True)
        ws.add_data_validation(dv)
        literal_cols = {
            COL[n]
            for n in (
                "Alvo (x)",
                "SD grupo",
                "Média todos",
                "SD todos",
                "Resultado lab",
                "diff% publicado",
                "z publicado",
                "Código Edeia",
            )
        }
        check_cols = (COL["Verificação diff%"], COL["Verificação z (SD do grupo)"])
        for r, row in enumerate(rows, start=2):
            for c, value in enumerate(row, start=1):
                cell = ws.cell(row=r, column=c, value=value)
                cell.font = Font(name=FONT, size=10)
                if c in literal_cols:
                    cell.number_format = "@"  # literal: não deixar o Excel converter
            for c in check_cols:
                cell = ws.cell(row=r, column=c)
                v = str(cell.value or "")
                cell.fill = (
                    OK_FILL
                    if v.startswith("coerente")
                    else BAD_FILL
                    if v == "incoerente"
                    else WARN_FILL
                )
            if not str(row[COL["Avaliação do organizador"] - 1]).startswith("avaliado"):
                ws.cell(row=r, column=COL["Avaliação do organizador"]).fill = WARN_FILL
            if row[COL["Avisos da extracção"] - 1]:
                ws.cell(row=r, column=COL["Avisos da extracção"]).fill = WARN_FILL
            if with_input:
                for name in ("CONFIRMAÇÃO", "Valor correcto (se errado)", "Observações"):
                    cell = ws.cell(row=r, column=COL[name])
                    cell.fill = INPUT_FILL
                    cell.font = Font(name=FONT, size=10, color="0000FF")
                dv.add(f"{get_column_letter(COL['CONFIRMAÇÃO'])}{r}")
        last_row = len(rows) + 1
        ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{max(last_row, 2)}"
        return last_row

    ws = wb.create_sheet("Verificar")
    last = fill_sheet(ws, core_rows, with_input=True)
    ws.cell(row=1, column=COL["CONFIRMAÇÃO"]).comment = Comment(
        "Escolher Correcto ou Corrigir após comparar com o PDF.", "AEQ Manager"
    )
    fora = wb.create_sheet("Fora do CORE")
    fill_sheet(fora, other_rows, with_input=False)

    # --- Analitos -----------------------------------------------------------------------
    an = wb.create_sheet("Analitos")
    an_headers = [
        ("Programa", 30),
        ("Analito (PDF)", 32),
        ("Equipamento", 14),
        ("Código Edeia (proposto)", 14),
        ("Análise Edeia", 40),
        ("Estado", 14),
        ("Confirmar código (Sim/Não)", 16),
        ("Nota", 50),
    ]
    _style_header(an, an_headers)
    an.freeze_panes = "A2"
    dv2 = DataValidation(type="list", formula1='"Sim,Não"', allow_blank=True)
    an.add_data_validation(dv2)
    seen: dict[tuple[str, str, str], None] = {}
    for rep in reports:
        for p in rep.pages:
            seen.setdefault(
                (rep.scheme_literal, p.analyte_literal, p.instrument_literal or ""), None
            )
    for r, (scheme, analyte, instr) in enumerate(sorted(seen), start=2):
        m = ANALYTE_MAP.get(analyte, {})
        code = m.get("codigo_edeia", "")
        state = m.get("estado", "sem mapeamento")
        if code and EDEIA and code not in EDEIA:
            state = "código inexistente na listagem"
        values = [scheme, analyte, instr, code, EDEIA.get(code, ""), state, None, m.get("nota", "")]
        for c, v in enumerate(values, start=1):
            cell = an.cell(row=r, column=c, value=v)
            cell.font = Font(name=FONT, size=10)
        an.cell(row=r, column=4).number_format = "@"
        an.cell(row=r, column=7).fill = INPUT_FILL
        an.cell(row=r, column=7).font = Font(name=FONT, size=10, color="0000FF")
        dv2.add(f"G{r}")

    # --- Resumo (fórmulas) --------------------------------------------------------------
    rs = wb.create_sheet("Resumo", 1)
    rs.column_dimensions["A"].width = 52
    rs.column_dimensions["B"].width = 12
    L = {n: get_column_letter(COL[n]) for n in COL}
    rng = lambda n: f"Verificar!{L[n]}2:{L[n]}{max(last, 2)}"  # noqa: E731
    summary = [
        ("Linhas do CORE a verificar", f"=COUNTA({rng('Amostra')})"),
        (
            "Linhas fora do CORE (não analisadas)",
            f"=COUNTA('Fora do CORE'!{L['Amostra']}2:{L['Amostra']}{len(other_rows) + 2})",
        ),
        ("Confirmadas como correctas", f'=COUNTIF({rng("CONFIRMAÇÃO")},"Correcto")'),
        ("Marcadas para corrigir", f'=COUNTIF({rng("CONFIRMAÇÃO")},"Corrigir")'),
        (
            "Sem avaliação do organizador (sem valor-alvo)",
            f'=COUNTIF({rng("Avaliação do organizador")},"sem avaliação*")',
        ),
        (
            "Sem z publicado pelo organizador (só diff%)",
            f'=COUNTIF({rng("Avaliação do organizador")},"sem z publicado*")',
        ),
        ("diff% coerente", f'=COUNTIF({rng("Verificação diff%")},"coerente")'),
        ("diff% incoerente", f'=COUNTIF({rng("Verificação diff%")},"incoerente")'),
        (
            "z coerente (verificação completa)",
            f'=COUNTIF({rng("Verificação z (SD do grupo)")},"coerente")',
        ),
        (
            "z coerente (parcial: SD impresso como <x)",
            f'=COUNTIF({rng("Verificação z (SD do grupo)")},"coerente (verificação parcial)")',
        ),
        ("z incoerente", f'=COUNTIF({rng("Verificação z (SD do grupo)")},"incoerente")'),
        ("z não verificável", f'=COUNTIF({rng("Verificação z (SD do grupo)")},"não verificável*")'),
    ]
    rs.cell(row=1, column=1, value="Indicador").font = Font(name=FONT, bold=True)
    rs.cell(row=1, column=2, value="Valor").font = Font(name=FONT, bold=True)
    for r, (label, formula) in enumerate(summary, start=2):
        rs.cell(row=r, column=1, value=label).font = Font(name=FONT, size=10)
        rs.cell(row=r, column=2, value=formula).font = Font(name=FONT, size=10)
    if unmapped:
        rs.cell(
            row=len(summary) + 3,
            column=1,
            value="Analitos sem mapeamento (em quarentena): " + ", ".join(unmapped),
        ).font = Font(name=FONT, size=10, bold=True, color="C00000")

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
    zi = COL["Verificação z (SD do grupo)"] - 1
    di = COL["Verificação diff%"] - 1
    return {
        "core": len(core_rows),
        "fora_core": len(other_rows),
        "sem_mapeamento": len(unmapped),
        "d_incoerentes": sum(1 for x in core_rows if x[di] == "incoerente"),
        "z_coerente": sum(1 for x in core_rows if x[zi] == "coerente"),
        "z_parcial": sum(1 for x in core_rows if x[zi] == "coerente (verificação parcial)"),
        "z_incoerente": sum(1 for x in core_rows if x[zi] == "incoerente"),
        "z_nao_verificavel": sum(1 for x in core_rows if str(x[zi]).startswith("não")),
        "historico": r - 2,
    }


if __name__ == "__main__":
    args = sys.argv[1:]
    edeia_path: Path | None = None
    if args and args[0].startswith("--edeia="):
        edeia_path = Path(args.pop(0).split("=", 1)[1])
    ANALYTE_MAP.update(load_map())
    EDEIA.update(load_edeia(edeia_path))
    out_path = Path(args[0])
    print(build(out_path, [Path(p) for p in args[1:]]))
