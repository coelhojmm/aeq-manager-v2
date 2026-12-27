"""Exportação do relatório por período / comprovativo por analito para PDF e Excel.

Os dois formatos consomem o MESMO dicionário de ``period_report`` (sem recalcular nada),
para que ecrã, PDF e Excel mostrem os mesmos números.

PDF: A4 horizontal (desenho de 27/12/2026). Em destaque: analitos, equipamentos e período; depois
os indicadores, as falhas com o tratamento registado e os resultados, um bloco por analito. A
lista dos documentos de origem com SHA-256 está na aplicação e no Excel, não no PDF.
Cabeçalho, cores e tipo de letra comuns ao relatório mensal: ``report_style``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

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


def is_certificate(rep: dict[str, Any]) -> bool:
    """Comprovativo = há analitos ou equipamentos escolhidos; senão é um relatório por período."""
    return bool(rep["resumo"]["analitos_filtro"] or rep["resumo"]["equipamentos_filtro"])


def title_of(rep: dict[str, Any]) -> str:
    return (
        "Comprovativo de Avaliação Externa da Qualidade"
        if is_certificate(rep)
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
        ("Gerado em", _date(s["elaborado_em"])),
        ("Responsável", s["responsavel"]),
    ]


# Já estão no cabeçalho do PDF e do ecrã; no Excel, que não tem cabeçalho, ficam na lista.
_IN_HEADER = {"Área", "Período", "Gerado em", "Responsável"}


def detail_lines(rep: dict[str, Any]) -> list[tuple[str, str]]:
    """Itens da primeira página que não estão no cabeçalho (PDF e ecrã)."""
    return [(k, v) for k, v in summary_lines(rep) if k not in _IN_HEADER]


def kpi_groups(rep: dict[str, Any]) -> list[tuple[str, list[tuple[str, str]], bool]]:
    """Indicadores em três blocos (título, itens, realçar), iguais no PDF e no ecrã."""
    s = rep["resumo"]
    fc = s["falhas_por_causa"]
    several = s["analitos_avaliados"] > 1
    results = [
        ("Resultados avaliados", str(s["resultados_avaliados"])),
        ("Aceitáveis", str(s["aceitaveis"])),
    ]
    failures = [
        ("Falhas do método", str(s["falhas"])),
        ("% falhas", "-" if s["pct_falhas"] is None else f"{_num(s['pct_falhas'])} %"),
    ]
    if several:  # com um só analito não acrescenta nada
        results.append(("Analitos avaliados", str(s["analitos_avaliados"])))
        failures.append(("Analitos com falha", str(s["analitos_com_falha"])))
    admin = fc["administrativas"] + s["falhas_administrativas_sem_resultado"]
    return [
        ("Resultados", results, False),
        ("Falhas", failures, s["falhas"] > 0),
        (
            "Contados à parte",
            [
                ("Pendentes (aval. técnica)", str(s["avaliacao_tecnica"])),
                ("Não avaliáveis", str(s["nao_avaliaveis"])),
                ("Falhas administrativas / externas", f"{admin} / {fc['externas']}"),
            ],
            False,
        ),
    ]


def _by_model(equipment: list[str]) -> str:
    """«CRL-511 (XR-10)», «CRL-512 (XR-10)» → «CRL-511, CRL-512 (XR-10)»."""
    groups: dict[str, list[str]] = {}
    for e in equipment:
        name, _, model = e.partition(" (")
        groups.setdefault(model.rstrip(")"), []).append(name)
    return "; ".join(", ".join(n) + (f" ({m})" if m else "") for m, n in groups.items())


def focus_items(rep: dict[str, Any]) -> list[tuple[str, str]]:
    """O que o documento abrange, em destaque logo abaixo do cabeçalho (PDF e ecrã)."""
    s = rep["resumo"]
    names = list(dict.fromkeys(r["analito_curto"] for r in rep["resultados"]))
    n_eq = len(s["equipamentos"])
    if s["analitos_filtro"]:
        names = [a.rpartition(" (")[0] for a in s["analitos_filtro"]]
    if s["analitos_filtro"] or 0 < len(names) <= 3:
        analytes = ", ".join(names)
    else:
        analytes = f"Todos ({len(names)})"
    if s["equipamentos_filtro"]:
        full = {e.partition(" (")[0]: e for e in s["equipamentos"]}
        equipment = _by_model([full.get(f, f) for f in s["equipamentos_filtro"]])
    else:
        equipment = _by_model(s["equipamentos"]) if 0 < n_eq <= 4 else f"Todos ({n_eq})"
    schemes: dict[str, set[str]] = {}
    for r in rep["resultados"]:
        schemes.setdefault(r["organizador"].title(), set()).add(r["programa"])
    items = [
        ("Analitos" if len(names) != 1 else "Analito", analytes),
        ("Equipamentos" if n_eq != 1 else "Equipamento", equipment),
        (
            "Programas de AEQ",
            "; ".join(f"{o} {', '.join(sorted(c))}" for o, c in sorted(schemes.items())) or "-",
        ),
    ]
    if s["finalidade"]:
        items.append(("Finalidade", s["finalidade"]))
    if s["destinatario"]:
        items.append(("Destinatário ou referência", s["destinatario"]))
    return items


def criterion_text(row: dict[str, Any]) -> str:
    """Justificação do motor («|SDI| 1.19 ≤ 3.0») com vírgula decimal."""
    return re.sub(r"(?<=\d)\.(?=\d)", ",", str(row["justificacao"] or row["contagem"]))


def treatment_text(f: dict[str, Any]) -> list[tuple[str, str]]:
    """Tratamento de uma falha: o que está no caso e os comentários escolhidos."""
    lines = list(f["tratamento"]) + [("Comentário", c) for c in f["comentarios"]]
    return lines or [("Tratamento", "causa e justificação ainda por registar.")]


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
    from itertools import groupby

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from aeq.services import report_style as rs

    rs.register_fonts()
    s = rep["resumo"]
    width = 273 * mm
    body = ParagraphStyle(
        "b", parent=getSampleStyleSheet()["Normal"], fontName=rs.FONT, fontSize=8.5, leading=11
    )
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=9)
    strong = ParagraphStyle("sb", parent=small, fontName=rs.FONT_BOLD)
    h2 = ParagraphStyle(
        "h2",
        parent=body,
        fontName=rs.FONT_BOLD,
        fontSize=12,
        leading=15,
        spaceBefore=8,
        spaceAfter=4,
        textColor=rs.NAVY,
    )
    band_l = ParagraphStyle("bl", parent=body, fontName=rs.FONT_BOLD, fontSize=13, leading=16)
    band_l.textColor = rs.NAVY
    band_r = ParagraphStyle("br", parent=body, alignment=2, textColor=rs.INK2)

    def P(text: Any, style: Any = small) -> Any:
        # Escapado: um comentário com «<» ou «&» não pode ser lido como formatação.
        return Paragraph(escape(_safe(text)), style)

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
            width,
            title=title_of(rep),
            subtitle=f"Área {s['area']}",
            right=f"{_date(s['desde'])} a {_date(s['ate'])}",
            right_sub="pela data de tratamento",
            meta=[
                ("Gerado em", f"{_date(s['elaborado_em'])} por {generated_by}"),
                ("Responsável", s["responsavel"]),
            ],
        ),
        Spacer(1, 3 * mm),
    ]
    # Em destaque: a que analitos, equipamentos e programas se refere o documento.
    items = focus_items(rep)
    labels = ParagraphStyle("fl", parent=body, textColor=rs.INK2)
    cells = []
    for k, (label, value) in enumerate(items):
        big = 16 if k < 2 else 11  # analitos e equipamentos são o assunto do documento
        size = big if len(value) <= 32 else 11 if len(value) <= 160 else 8.5
        cells.append(
            [
                P(label, labels),
                P(
                    value,
                    ParagraphStyle(
                        f"f{k}",
                        parent=body,
                        fontName=rs.FONT_BOLD,
                        fontSize=size,
                        leading=size * 1.2,
                        textColor=rs.NAVY,
                    ),
                ),
            ]
        )
    weights = [2.0, 1.7, *([1.1] * (len(items) - 2))]
    focus = Table([cells], colWidths=[width * w / sum(weights) for w in weights])
    focus.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story += [
        focus,
        rs.KpiPanels(width, kpi_groups(rep)),
        Spacer(1, 1.5 * mm),
        P(exclusion_note(rep)),
    ]
    if s["ensaios_sem_data_tratamento"]:
        story.append(
            P(
                "Atenção: ensaios no âmbito sem data de tratamento (NÃO incluídos): "
                + ", ".join(s["ensaios_sem_data_tratamento"])
                + ".",
                strong,
            )
        )

    def table(
        data: list[list[Any]], widths: Sequence[float], extra: list[Any], head: int = 1
    ) -> Any:
        t = Table(data, colWidths=[w * mm for w in widths], repeatRows=head)
        t.setStyle(
            TableStyle(
                [
                    ("GRID", (0, head - 1), (-1, -1), 0.3, line),
                    ("FONTNAME", (0, head), (-1, -1), rs.FONT),
                    ("FONTSIZE", (0, head), (-1, -1), 7.5),
                    ("LEADING", (0, head), (-1, -1), 9),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, head - 1), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, head - 1), (-1, -1), 2.5),
                    ("LEFTPADDING", (0, head - 1), (-1, -1), 3),
                    ("RIGHTPADDING", (0, head - 1), (-1, -1), 3),
                    ("BACKGROUND", (0, head - 1), (-1, head - 1), soft),
                    ("TEXTCOLOR", (0, head), (-1, -1), ink),
                    *extra,
                ]
            )
        )
        return t

    red, amber = colors.HexColor("#fbe3e3"), colors.HexColor("#fdf0d5")

    # Falhas e o seu tratamento, antes dos resultados: é o que o leitor externo procura.
    story.append(P("Falhas e respectivo tratamento", h2))
    if rep["falhas"]:
        head = ["Analito", "Ensaio", "Amostra / equip.", "Resultado", "BIAS % / ETa %", "Causa"]
        head += ["Justificação, acções e comentários", "Estado"]
        data: list[list[Any]] = [[P(h, strong) for h in head]]
        extra: list[Any] = []
        for i, f in enumerate(rep["falhas"], start=1):
            cause = str(f["causa"]) + (f" ({f['subcategoria']})" if f["subcategoria"] else "")
            if not f["imputavel_metodo"]:
                cause += " - não imputável ao método"
            data.append(
                [
                    P(f["analito"], strong),
                    P(f"{f['programa']} {f['ronda']}, {_date(f['data_tratamento'])}"),
                    P(f"{f['amostra']} / {f['equipamento'] or '-'}"),
                    P(f"{_value(f)} {f['unidade'] or ''}"),
                    P(f"{_num(f['bias_pct'], 1)} / {_num(f['eta_pct'], 1)}"),
                    P(cause),
                    [
                        Paragraph(f"<b>{escape(_safe(k))}:</b> {escape(_safe(v))}", small)
                        for k, v in treatment_text(f)
                    ],
                    P(f["estado_caso"] if f["caso_id"] else "por tratar"),
                ]
            )
            if f["caso_id"] is None:
                extra.append(("BACKGROUND", (7, i), (7, i), amber))
        story.append(table(data, [34, 28, 27, 22, 22, 32, 84, 24], extra))
    else:
        story.append(P("Sem falhas no período e âmbito indicados.", body))

    # Resultados, um bloco por analito; o nome repete-se quando a tabela muda de página.
    story.append(P("Resultados", h2))
    if not rep["resultados"]:
        story.append(P("Sem resultados no âmbito.", body))
    head = ["Programa", "Ronda", "Tratado", "Amostra", "Equipamento", "Resultado", "Unidade"]
    head += ["Alvo*", "BIAS %", "ETa %", "SDI", "Frente a", "Decisão", "Critério"]
    period = f"{_date(s['desde'])} a {_date(s['ate'])}"
    for _code, group in groupby(rep["resultados"], key=lambda r: r["codigo_edeia"]):
        rows = list(group)
        n, bad = len(rows), sum(1 for r in rows if r["falha_metodo"])
        info = f"{period} · {n} resultado{'s' if n != 1 else ''} · " + (
            f"{bad} falha{'s' if bad != 1 else ''}" if bad else "sem falhas do método"
        )
        title = P(rows[0]["analito_curto"], band_l)
        data = [
            [title, *[""] * 6, P(info, band_r), *[""] * 6],
            [P(h, strong) for h in head],
        ]
        extra = [
            ("SPAN", (0, 0), (6, 0)),
            ("SPAN", (7, 0), (-1, 0)),
            ("BACKGROUND", (0, 0), (-1, 0), rs.PANEL),
            ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 5),
            ("ALIGN", (5, 2), (5, -1), "RIGHT"),
            ("ALIGN", (7, 2), (10, -1), "RIGHT"),
        ]
        for i, r in enumerate(rows, start=2):
            data.append(
                [
                    P(f"{r['organizador'].title()} {r['programa']}"),
                    _safe(r["ronda"]),
                    _date(r["data_tratamento"]),
                    _safe(r["amostra"]),
                    _safe(r["equipamento"] or "-"),
                    _value(r),
                    P(r["unidade"] or ""),
                    _num(r["alvo"]),
                    _num(r["bias_pct"], 1),
                    _num(r["eta_pct"], 1),
                    _num(r["sdi"], 2),
                    _safe(r["frente_a"] or "-"),
                    P(r["decisao"]),
                    P(criterion_text(r)),
                ]
            )
            if r["decisao"].startswith("Falha"):
                extra.append(("BACKGROUND", (12, i), (12, i), red))
            elif r["contagem"].startswith("pendente"):
                extra.append(("BACKGROUND", (12, i), (12, i), amber))
        widths = [28, 12, 18, 15, 22, 18, 17, 15, 14, 13, 12, 15, 26, 48]  # = 273 mm
        story += [table(data, widths, extra, head=2), Spacer(1, 4 * mm)]
    n_docs = len(rep["documentos"])
    story.append(
        P(
            "* Alvo = valor de referência do grupo usado na decisão (coluna «Frente a»): «peer» = "
            "valor-alvo atribuído pelo organizador ao grupo do método; «todos» = média de todos os "
            "métodos publicada pelo organizador (peer com n < 10). O BIAS % é calculado contra "
            f"este valor. Resultados extraídos de {n_docs} relatório(s) do organizador, "
            "identificados e consultáveis na aplicação do laboratório."
        )
    )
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
    if s["equipamentos_filtro"]:
        scope.append("Equipamentos: " + ", ".join(s["equipamentos_filtro"]))
    if s["finalidade"]:
        scope.append(f"Finalidade: {s['finalidade']}")
    if s["destinatario"]:
        scope.append(f"Destinatário ou referência: {s['destinatario']}")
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

    wf = wb.create_sheet("Falhas")
    fcols = ["Analito", "Programa", "Ronda", "Data tratamento", "Amostra", "Equipamento"]
    fcols += ["Causa", "Imputável ao método", "Tratamento", "Estado"]
    for j, h in enumerate(fcols, start=1):
        c = wf.cell(1, j, h)
        c.font, c.fill = bold, fill
    for i, f in enumerate(rep["falhas"], start=2):
        values = [f["analito"], f["programa"], f["ronda"], f["data_tratamento"], f["amostra"]]
        values += [f["equipamento"], f["causa"], "sim" if f["imputavel_metodo"] else "não"]
        values += ["\n".join(f"{k}: {v}" for k, v in treatment_text(f))]
        values += [f["estado_caso"] if f["caso_id"] else "por tratar"]
        for j, v in enumerate(values, start=1):
            c = wf.cell(i, j, v)
            c.font, c.alignment = font, Alignment(wrap_text=True, vertical="top")
            if j == 4:
                c.number_format = "DD/MM/YYYY"
    for col, w in {"A": 26, "D": 15, "F": 16, "G": 26, "H": 18, "I": 80, "J": 20}.items():
        wf.column_dimensions[col].width = w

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
