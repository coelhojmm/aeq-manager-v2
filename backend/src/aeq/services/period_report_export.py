"""Exportação do relatório por período / comprovativo por analito para PDF e Excel.

Os dois formatos consomem o MESMO dicionário de ``period_report`` (sem recalcular nada),
para que ecrã, PDF e Excel mostrem os mesmos números.

PDF: A4 horizontal. Página 1 com o quadro-resumo pedido a 18/12/2026; depois a tabela de
resultados; no fim, a lista dos documentos de origem com SHA-256 (rastreabilidade para
auditorias). Cabeçalho, cores e tipo de letra comuns ao relatório mensal: ``report_style``.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from typing import Any

from aeq.services.report_style import safe_text


def _safe(text: Any) -> str:
    """Texto para o PDF (ver ``report_style.safe_text``)."""
    return safe_text(text)


def _num(value: Any, places: int | None = None) -> str:
    """Decimal → texto PT (vírgula). ``places`` arredonda só na apresentação."""
    if value is None or value == "":
        return "-"
    d = Decimal(str(value))
    if places is not None:
        d = d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    s = format(d, "f")
    return s.replace(".", ",")


def _date(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.strftime("%d/%m/%Y")
    return str(value or "-")


def _value(row: dict[str, Any]) -> str:
    if row["resultado"] is None:
        return _safe(row.get("qualitativo") or "-")
    op = row.get("operador")
    prefix = "" if op in (None, "=") else f"{op} "
    return _safe(f"{prefix}{_num(row['resultado'])}")


def title_of(rep: dict[str, Any]) -> str:
    return (
        "Comprovativo de Avaliação Externa da Qualidade"
        if rep["resumo"]["analitos_filtro"]
        else "Relatório de Avaliação Externa da Qualidade"
    )


def summary_lines(rep: dict[str, Any]) -> list[tuple[str, str]]:
    """Itens da primeira página, pela ordem pedida (comum ao PDF e ao Excel)."""
    s = rep["resumo"]
    fc = s["falhas_por_causa"]
    pct = s["pct_falhas"]
    return [
        ("Área", s["area"]),
        ("Período", f"desde {_date(s['desde'])} a {_date(s['ate'])}"),
        ("N.º total de resultados avaliados", str(s["resultados_avaliados"])),
        ("N.º total de analitos avaliados", str(s["analitos_avaliados"])),
        ("N.º total de falhas do método", str(s["falhas"])),
        ("   com causa analítica confirmada", str(fc["analiticas"])),
        ("   com causa indeterminada", str(fc["indeterminadas"])),
        ("   causa ainda por classificar", str(fc["por_classificar"])),
        ("N.º total de analitos com falha", str(s["analitos_com_falha"])),
        ("Percentagem total de falhas", "-" if pct is None else f"{_num(pct)} %"),
        ("Falhas administrativas (não imputáveis ao método)", str(fc["administrativas"])),
        ("Falhas externas ao laboratório (não imputáveis ao método)", str(fc["externas"])),
        (
            "Falhas administrativas sem resultado (ex.: envio)",
            str(s["falhas_administrativas_sem_resultado"]),
        ),
        ("Pendentes: requerem avaliação técnica", str(s["avaliacao_tecnica"])),
        ("Elaborado em / por", f"{_date(s['elaborado_em'])} - {s['responsavel']}"),
    ]


# Já estão no cabeçalho do PDF e do ecrã; no Excel, que não tem cabeçalho, ficam na lista.
_IN_HEADER = {"Área", "Período", "Elaborado em / por"}


def detail_lines(rep: dict[str, Any]) -> list[tuple[str, str]]:
    """Itens da primeira página que não estão no cabeçalho (PDF e ecrã)."""
    return [(k, v) for k, v in summary_lines(rep) if k not in _IN_HEADER]


def exclusion_note(rep: dict[str, Any]) -> str:
    s = rep["resumo"]
    parts = [
        f"{s['nao_avaliaveis']} não avaliáveis",
        f"{s['por_avaliar']} por avaliar",
        f"{s['educativos']} educativos",
        f"{s['nao_submetidos']} não submetidos",
        f"{s['excluidos_ocorrencia']} excluídos por ocorrência",
        f"{s['avaliacao_tecnica']} pendentes de avaliação técnica",
    ]
    return (
        "Fora do denominador (contados à parte): " + "; ".join(parts) + ". "
        "% de falhas = falhas do método ÷ resultados avaliados; as falhas administrativas e "
        "externas ficam nos avaliados mas não contam como falha do método. "
        "Período pela data de tratamento de cada ensaio."
    )


# ---------------------------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------------------------
def to_pdf(rep: dict[str, Any], *, generated_by: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    from aeq.services import report_style as rs

    rs.register_fonts()
    s = rep["resumo"]
    base = getSampleStyleSheet()
    body = ParagraphStyle(
        "b",
        parent=base["Normal"],
        fontName=rs.FONT,
        fontSize=8.5,
        leading=11,
        alignment=TA_LEFT,
    )
    small = ParagraphStyle("s", parent=body, fontSize=7, leading=8.6)
    h2 = ParagraphStyle(
        "h2",
        parent=body,
        fontName=rs.FONT_BOLD,
        fontSize=11,
        leading=14,
        spaceBefore=6,
        spaceAfter=4,
        textColor=rs.NAVY,
    )
    ink, line, soft = (
        colors.HexColor("#191919"),
        colors.HexColor("#d5d8de"),
        colors.HexColor("#f3f5f8"),
    )

    buf = BytesIO()
    generated = datetime.now().strftime("%d/%m/%Y %H:%M")

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont(rs.FONT, 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(
            12 * mm,
            8 * mm,
            _safe(f"AEQ Manager 2.0 - {s['versao']} - gerado em {generated} por {generated_by}"),
        )
        canvas.drawRightString(285 * mm, 8 * mm, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm - rs.FRAME_PAD,
        rightMargin=12 * mm - rs.FRAME_PAD,
        topMargin=10 * mm - rs.FRAME_PAD,
        bottomMargin=13 * mm - rs.FRAME_PAD,
        title=_safe(title_of(rep)),
        author=_safe(s["responsavel"]),
    )
    story: list[Any] = [
        rs.ReportHeader(
            273 * mm,
            title=title_of(rep),
            subtitle=f"Área {s['area']}",
            right=f"{_date(s['desde'])} a {_date(s['ate'])}",
            right_sub="pela data de tratamento",
            meta=[
                ("Elaborado em", _date(s["elaborado_em"])),
                ("Gerado por", generated_by),
                ("Responsável", s["responsavel"]),
            ],
        ),
        Spacer(1, 3 * mm),
    ]
    scope = []
    if s["programas"]:
        scope.append("Programas: " + ", ".join(s["programas"]))
    if s["analitos_filtro"]:
        scope.append("Analitos: " + "; ".join(s["analitos_filtro"]))
    story.append(Paragraph(_safe(" | ".join(scope) or "Todos os programas e analitos"), body))
    story.append(Spacer(1, 4 * mm))

    lines = detail_lines(rep)
    key_rows = {
        "N.º total de resultados avaliados",
        "N.º total de falhas do método",
        "N.º total de analitos com falha",
        "Percentagem total de falhas",
    }
    sub = ParagraphStyle(
        "sub", parent=body, leftIndent=10 * mm, textColor=colors.HexColor("#4a4f57")
    )
    t = Table(
        [
            [
                Paragraph(_safe(k.strip()), sub if k.startswith(" ") else body),
                Paragraph(_safe(v), body),
            ]
            for k, v in lines
        ],
        colWidths=[95 * mm, 70 * mm],
        hAlign="LEFT",
    )
    style: list[Any] = [
        ("GRID", (0, 0), (-1, -1), 0.4, line),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    for i, (k, _) in enumerate(lines):
        if k in key_rows:
            style += [
                ("BACKGROUND", (0, i), (-1, i), soft),
                ("FONTNAME", (0, i), (-1, i), rs.FONT_BOLD),
            ]
    t.setStyle(TableStyle(style))
    story += [t, Spacer(1, 3 * mm), Paragraph(_safe(exclusion_note(rep)), small)]
    if s["ensaios_sem_data_tratamento"]:
        story.append(
            Paragraph(
                _safe(
                    "Atenção: ensaios no âmbito sem data de tratamento (NÃO incluídos): "
                    + ", ".join(s["ensaios_sem_data_tratamento"])
                    + "."
                ),
                small,
            )
        )

    # Tabela de resultados
    story += [PageBreak(), Paragraph("Resultados", h2)]
    head = [
        "Analito",
        "Programa",
        "Ronda",
        "Tratado",
        "Amostra",
        "Equip.",
        "Resultado",
        "Unid.",
        "Alvo*",
        "BIAS %",
        "ETa %",
        "SDI",
        "Frente a",
        "Decisão",
        "Justificação",
    ]
    data: list[list[Any]] = [[Paragraph(f"<b>{h}</b>", small) for h in head]]
    for r in rep["resultados"]:
        data.append(
            [
                Paragraph(_safe(f"{r['analito']} ({r['codigo_edeia']})"), small),
                Paragraph(_safe(f"{r['organizador']} {r['programa']}"), small),
                _safe(r["ronda"]),
                _date(r["data_tratamento"]),
                _safe(r["amostra"]),
                _safe(r["equipamento"] or "-"),
                _value(r),
                Paragraph(_safe(r["unidade"] or ""), small),
                _num(r["alvo"]),
                _num(r["bias_pct"], 1),
                _num(r["eta_pct"], 1),
                _num(r["sdi"], 2),
                _safe(r["frente_a"] or "-"),
                Paragraph(_safe(r["decisao"]), small),
                Paragraph(_safe(r["justificacao"] or r["contagem"]), small),
            ]
        )
    widths = [36, 22, 13, 17, 15, 13, 18, 12, 14, 13, 12, 11, 14, 22, 41]  # = 273 mm
    rt = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    rstyle: list[Any] = [
        ("GRID", (0, 0), (-1, -1), 0.3, line),
        ("FONTNAME", (0, 1), (-1, -1), rs.FONT),
        ("FONTSIZE", (0, 1), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), soft),
        ("ALIGN", (6, 1), (11, -1), "RIGHT"),
        ("TEXTCOLOR", (0, 0), (-1, -1), ink),
    ]
    for i, r in enumerate(rep["resultados"], start=1):
        if r["decisao"].startswith("Falha"):
            rstyle.append(("BACKGROUND", (13, i), (13, i), colors.HexColor("#fbe3e3")))
    rt.setStyle(TableStyle(rstyle))
    story.append(rt if rep["resultados"] else Paragraph("Sem resultados no âmbito.", body))
    story.append(
        Paragraph(
            _safe(
                "* Alvo = valor de referência do grupo usado na decisão (coluna «Frente a»): "
                "«peer» = valor-alvo atribuído pelo organizador ao grupo do método; «todos» = "
                "média de todos os métodos publicada pelo organizador (peer com n < 10). O BIAS% "
                "é calculado contra este valor."
            ),
            small,
        )
    )

    # Documentos de origem
    story += [Spacer(1, 5 * mm), Paragraph("Documentos de origem (relatórios do organizador)", h2)]
    docs: list[list[Any]] = [
        [
            Paragraph("<b>Programa</b>", small),
            Paragraph("<b>Documento</b>", small),
            Paragraph("<b>SHA-256</b>", small),
        ]
    ]
    docs += [
        [_safe(d["programa"]), Paragraph(_safe(d["nome"]), small), Paragraph(d["sha256"], small)]
        for d in rep["documentos"]
    ]
    dt = Table(docs, colWidths=[22 * mm, 110 * mm, 140 * mm], repeatRows=1)
    dt.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.3, line),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("BACKGROUND", (0, 0), (-1, 0), soft),
            ]
        )
    )
    story.append(dt)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------------------------
def to_xlsx(rep: dict[str, Any], *, generated_by: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    font, bold = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
    title = Font(name="Arial", size=14, bold=True)
    fill = PatternFill("solid", fgColor="F3F5F8")
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Resumo"
    ws["A1"] = title_of(rep)
    ws["A1"].font = title
    s = rep["resumo"]
    scope = []
    if s["programas"]:
        scope.append("Programas: " + ", ".join(s["programas"]))
    if s["analitos_filtro"]:
        scope.append("Analitos: " + "; ".join(s["analitos_filtro"]))
    ws["A2"] = " | ".join(scope) or "Todos os programas e analitos"
    ws["A2"].font = font
    row = 4
    for k, v in summary_lines(rep):
        ws.cell(row, 1, k).font = bold if not k.startswith(" ") else font
        c = ws.cell(row, 2, v)
        c.font = font
        c.alignment = Alignment(horizontal="right")
        if k in (
            "N.º total de falhas do método",
            "Percentagem total de falhas",
            "N.º total de resultados avaliados",
            "N.º total de analitos com falha",
        ):
            ws.cell(row, 1).fill = fill
            c.fill = fill
        row += 1
    ws.cell(row + 1, 1, exclusion_note(rep)).font = Font(name="Arial", size=9, italic=True)
    if s["ensaios_sem_data_tratamento"]:
        ws.cell(
            row + 2,
            1,
            "Ensaios sem data de tratamento (não incluídos): "
            + ", ".join(s["ensaios_sem_data_tratamento"]),
        ).font = Font(name="Arial", size=9)
    ws.cell(
        row + 4, 1, f"Gerado por {generated_by} em {datetime.now():%d/%m/%Y %H:%M} ({s['versao']})"
    ).font = Font(name="Arial", size=8, color="666666")
    ws.column_dimensions["A"].width = 52
    ws.column_dimensions["B"].width = 34

    wr = wb.create_sheet("Resultados")
    cols = [
        ("Analito", "analito"),
        ("Código Edeia", "codigo_edeia"),
        ("Organizador", "organizador"),
        ("Programa", "programa"),
        ("Ronda", "ronda"),
        ("Data tratamento", "data_tratamento"),
        ("Amostra", "amostra"),
        ("Equipamento", "equipamento"),
        ("Equipamento no relatório (literal)", "equipamento_relatorio"),
        ("Operador", "operador"),
        ("Resultado", "resultado"),
        ("Qualitativo", "qualitativo"),
        ("Unidade", "unidade"),
        ("Alvo (grupo da decisão)", "alvo"),
        ("Alvo do organizador (peer)", "alvo_organizador"),
        ("BIAS %", "bias_pct"),
        ("ETa %", "eta_pct"),
        ("SDI", "sdi"),
        ("Frente a", "frente_a"),
        ("Decisão", "decisao"),
        ("Contagem", "contagem"),
        ("Causa (caso)", "causa"),
        ("Justificação", "justificacao"),
        ("Documento", "documento"),
        ("SHA-256", "documento_sha256"),
    ]
    for j, (h, _) in enumerate(cols, start=1):
        c = wr.cell(1, j, h)
        c.font, c.fill = bold, fill
    numeric = {"resultado", "alvo", "alvo_organizador", "bias_pct", "eta_pct", "sdi"}
    for i, r in enumerate(rep["resultados"], start=2):
        for j, (_, k) in enumerate(cols, start=1):
            cell_value: Any = r[k]
            if k in numeric and cell_value is not None:
                cell_value = float(cell_value)  # Excel guarda número; o valor exacto está no PDF/BD
            c = wr.cell(i, j, cell_value)
            c.font = font
            if k == "data_tratamento":
                c.number_format = "DD/MM/YYYY"
    for j, (h, _) in enumerate(cols, start=1):
        wr.column_dimensions[get_column_letter(j)].width = max(10, min(40, len(h) + 6))
    wr.freeze_panes = "A2"
    wr.auto_filter.ref = wr.dimensions

    wd = wb.create_sheet("Documentos")
    for j, h in enumerate(["Programa", "Documento", "SHA-256"], start=1):
        c = wd.cell(1, j, h)
        c.font, c.fill = bold, fill
    for i, d in enumerate(rep["documentos"], start=2):
        for j, k in enumerate(["programa", "nome", "sha256"], start=1):
            wd.cell(i, j, d[k]).font = font
    wd.column_dimensions["B"].width = 60
    wd.column_dimensions["C"].width = 70
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
