"""Relatório mensal de AEQ → PDF (A4 horizontal) e Excel.

Consome o dicionário de ``month_report`` sem recalcular nada (ecrã, PDF e Excel coincidem).

PDF:
  * página de rosto — faixa de título, indicadores, avisos, ensaios do mês, falhas e decisões,
    pendentes de meses anteriores, elaborado/validado (sem espaço para assinatura: decisão de
    20/12/2026);
  * uma secção por ensaio/ronda — cabeçalho, características das amostras, resultados com
    «Todos» e «Peer» lado a lado (como em 2023; o grupo usado na decisão vem sombreado),
    comparação entre equipamentos, falhas e comentários, ocorrências, critério e rastreabilidade.
"""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from typing import Any

from aeq.services.period_report_export import _date, _safe

GOLD = "#d4b106"  # faixa de título (cor do relatório de 2023)
INK_TITLE = "#1f2a7a"


def _n(value: Any, places: int | None = None) -> str:
    """Número em texto PT; ``places`` arredonda só na apresentação. None → «—»."""
    if value is None or value == "":
        return "-"
    try:
        d = Decimal(str(value))
    except ArithmeticError:
        return _safe(value)
    if places is not None:
        d = d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return format(d, "f").replace(".", ",")


def _lit(literal: Any) -> str:
    """Literal publicado (ex.: «0.08», «<0.1») com vírgula decimal, sem o reinterpretar."""
    return "-" if literal in (None, "") else _safe(str(literal).replace(".", ","))


def _pct(value: Any) -> str:
    return "-" if value is None else f"{_n(value, 1)} %"


def _result(row: dict[str, Any]) -> str:
    if row.get("resultado") is None:
        return _safe(row.get("qualitativo") or "-")
    op = row.get("operador")
    return _safe(("" if op in (None, "=") else f"{op} ") + _n(row["resultado"]))


def kpis(rep: dict[str, Any]) -> list[tuple[str, str]]:
    """Faixa de indicadores do rosto (comum a PDF, Excel e ecrã)."""
    s = rep["resumo"]
    fc = s["falhas_por_causa"]
    return [
        ("Ensaios tratados", str(s["ensaios_tratados"])),
        ("Resultados avaliados", str(s["resultados_avaliados"])),
        ("Analitos avaliados", str(s["analitos_avaliados"])),
        ("Falhas do método", str(s["falhas"])),
        ("% falhas", _pct(s["pct_falhas"])),
        ("Analitos com falha", str(s["analitos_com_falha"])),
        ("Pendentes (aval. técnica)", str(s["avaliacao_tecnica"])),
        ("Não avaliáveis", str(s["nao_avaliaveis"])),
        (
            "Falhas administrativas / externas",
            f"{fc['administrativas'] + s['falhas_administrativas_sem_resultado']} / "
            f"{fc['externas']}",
        ),
    ]


def counting_note(rep: dict[str, Any]) -> str:
    s = rep["resumo"]
    return (
        f"Período: {_date(rep['desde'])} a {_date(rep['ate'])}, pela data de tratamento de cada "
        "ensaio. % falhas = falhas do método ÷ resultados avaliados. As falhas administrativas e "
        "externas contam nos avaliados mas não como falha do método. Fora do denominador: "
        f"{s['nao_avaliaveis']} não avaliáveis, {s['avaliacao_tecnica']} pendentes de avaliação "
        f"técnica, {s['por_avaliar']} por avaliar, {s['educativos']} educativos, "
        f"{s['nao_submetidos']} não submetidos, {s['excluidos_ocorrencia']} excluídos por "
        "ocorrência."
    )


def failure_text(f: dict[str, Any]) -> str:
    """Justificação, acção e comentários de uma falha, num só texto."""
    parts = []
    if f["justificacao_accao"]:
        parts.append(f["justificacao_accao"])
    parts += f["comentarios"]
    return " · ".join(parts) or "-"


def cause_text(f: dict[str, Any]) -> str:
    out = str(f["causa"])
    if f.get("subcategoria"):
        out += f" ({f['subcategoria']})"
    if not f["imputavel_metodo"]:
        out += " - não imputável ao método"
    return out


# ---------------------------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------------------------
def to_pdf(rep: dict[str, Any], *, generated_by: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        CondPageBreak,
        KeepTogether,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    base = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=base["Normal"], fontName="Helvetica", fontSize=8, leading=10)
    small = ParagraphStyle("s", parent=body, fontSize=6.8, leading=8.2)
    tiny = ParagraphStyle("t", parent=body, fontSize=6.2, leading=7.4)
    h2 = ParagraphStyle(
        "h2",
        parent=body,
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        spaceBefore=5,
        spaceAfter=3,
        textColor=colors.HexColor(INK_TITLE),
    )
    band_style = ParagraphStyle(
        "band",
        parent=body,
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        alignment=1,
        textColor=colors.HexColor(INK_TITLE),
    )
    kpi_num = ParagraphStyle(
        "kn", parent=body, fontName="Helvetica-Bold", fontSize=15, leading=18, alignment=1
    )
    kpi_lbl = ParagraphStyle("kl", parent=small, alignment=1, textColor=colors.HexColor("#4a4f57"))
    line, soft = colors.HexColor("#d5d8de"), colors.HexColor("#f3f5f8")
    used = colors.HexColor("#fdf6d8")  # grupo usado na decisão
    red, amber = colors.HexColor("#fbe3e3"), colors.HexColor("#fdf0d5")
    width = 273 * mm

    def P(text: Any, style: Any = small) -> Any:
        return Paragraph(_safe(text), style)

    def H(text: str) -> Any:
        return Paragraph(f"<b>{_safe(text)}</b>", tiny)

    def grid(data: list[list[Any]], widths: list[float], extra: list[Any] | None = None) -> Any:
        t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        st: list[Any] = [
            ("GRID", (0, 0), (-1, -1), 0.3, line),
            ("BACKGROUND", (0, 0), (-1, 0), soft),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTSIZE", (0, 0), (-1, -1), 6.8),
            ("TOPPADDING", (0, 0), (-1, -1), 1.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ]
        t.setStyle(TableStyle(st + (extra or [])))
        return t

    def band(text: str, right: str) -> Any:
        t = Table(
            [[Paragraph(_safe(text), band_style), Paragraph(_safe(right), band_style)]],
            colWidths=[width * 0.78, width * 0.22],
        )
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(GOLD)),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        return t

    buf = BytesIO()
    generated = datetime.now().strftime("%d/%m/%Y %H:%M")

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 6.5)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(
            12 * mm,
            7 * mm,
            _safe(
                f"AEQ Manager 2.0 - {rep['versao']} - {rep['mes_nome']} - gerado em {generated} "
                f"por {generated_by}"
            ),
        )
        canvas.drawRightString(285 * mm, 7 * mm, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=10 * mm,
        bottomMargin=12 * mm,
        title=_safe(f"{rep['titulo']} - {rep['mes_nome']}"),
        author=_safe(rep["validado_por"]),
    )
    story: list[Any] = [
        band(f"AVALIAÇÃO EXTERNA DA QUALIDADE - {rep['area']}", rep["mes_nome"]),
        Spacer(1, 3 * mm),
    ]

    # 1. Indicadores
    k = kpis(rep)
    kt = Table(
        [
            [Paragraph(_safe(v), kpi_num) for _, v in k],
            [Paragraph(_safe(lb), kpi_lbl) for lb, _ in k],
        ],
        colWidths=[width / len(k)] * len(k),
    )
    kt.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.4, line),
                ("LINEBEFORE", (1, 0), (-1, -1), 0.4, line),
                ("BACKGROUND", (3, 0), (5, -1), soft),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story += [kt, Spacer(1, 1.5 * mm), P(counting_note(rep), tiny)]

    if rep["avisos"]:
        at = Table([[P("Atenção: " + " ".join(rep["avisos"]), small)]], colWidths=[width])
        at.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), amber)]))
        story += [Spacer(1, 2 * mm), at]

    # 2. Ensaios tratados no mês
    story.append(Paragraph("Ensaios tratados no mês", h2))
    head = [
        "Subárea",
        "Organizador",
        "Cód.",
        "Programa",
        "Ronda",
        "Tratado em",
        "Resultados",
        "Avaliados",
        "Falhas",
        "% falhas",
        "Não imput.",
        "Pendentes",
        "Não aval.",
    ]
    data: list[list[Any]] = [[H(h) for h in head]]
    for e in rep["ensaios"]:
        data.append(
            [
                P(e["subarea"]),
                P(e["organizador"]),
                P(e["programa"]),
                P(e["programa_nome"]),
                P(e["ronda"]),
                P(_date(e["data_tratamento"])),
                P(e["resultados_total"]),
                P(e["avaliados"]),
                P(e["falhas"]),
                P(_pct(e["pct_falhas"])),
                P(e["falhas_nao_imputaveis"]),
                P(e["pendentes"]),
                P(e["nao_avaliaveis"]),
            ]
        )
    s = rep["resumo"]
    data.append(
        [
            P("Total", tiny),
            "",
            "",
            "",
            "",
            "",
            P(sum(e["resultados_total"] for e in rep["ensaios"])),
            P(s["resultados_avaliados"]),
            P(s["falhas"]),
            P(_pct(s["pct_falhas"])),
            P(s["falhas_nao_imputaveis"]),
            P(s["avaliacao_tecnica"]),
            P(s["nao_avaliaveis"]),
        ]
    )
    extra: list[Any] = [
        ("FONTNAME", (0, len(data) - 1), (-1, len(data) - 1), "Helvetica-Bold"),
        ("BACKGROUND", (0, len(data) - 1), (-1, len(data) - 1), soft),
    ]
    for i, e in enumerate(rep["ensaios"], start=1):
        if e["falhas"]:
            extra.append(("BACKGROUND", (8, i), (8, i), red))
    if rep["ensaios"]:
        story.append(grid(data, [28, 22, 12, 62, 13, 19, 18, 17, 15, 17, 17, 17, 16], extra))
    else:
        story.append(P("Sem ensaios tratados neste mês.", body))

    # 3. Falhas do mês e decisões
    story.append(Paragraph("Falhas do mês e decisões", h2))
    if rep["falhas"]:
        head = [
            "Programa - ronda",
            "Analito",
            "Amostra",
            "Equip.",
            "Resultado",
            "BIAS % / ETa %",
            "SDI",
            "Frente a",
            "Causa",
            "Justificação, acção decidida e comentários",
            "Estado do caso",
        ]
        data = [[H(h) for h in head]]
        extra = []
        for i, f in enumerate(rep["falhas"], start=1):
            data.append(
                [
                    P(f"{f['programa']} - {f['ronda']}"),
                    P(f["analito"]),
                    P(f["amostra"]),
                    P(f["equipamento"] or "-"),
                    P(f"{_result(f)} {f['unidade'] or ''}"),
                    P(f"{_n(f['bias_pct'], 1)} / {_n(f['eta_pct'], 1)}"),
                    P(_n(f["sdi"], 2)),
                    P(f["frente_a"] or "-"),
                    P(cause_text(f)),
                    P(failure_text(f)),
                    P(f["estado_caso"] + (f" (caso {f['caso_id']})" if f["caso_id"] else "")),
                ]
            )
            if f["caso_id"] is None:
                extra.append(("BACKGROUND", (10, i), (10, i), amber))
        story.append(grid(data, [20, 26, 13, 15, 20, 19, 11, 13, 30, 82, 24], extra))
    else:
        story.append(P("Sem falhas neste mês.", body))

    # 4. Pendentes e casos em aberto de meses anteriores
    pa = rep["pendentes_anteriores"]
    story.append(Paragraph("Pendentes e casos em aberto de meses anteriores", h2))
    if not any(pa.values()):
        story.append(P("Nenhum.", body))
    if pa["casos_abertos"]:
        data = [
            [
                H(h)
                for h in [
                    "Caso",
                    "Estado",
                    "Causa",
                    "Ensaios",
                    "Analitos",
                    "Resultados",
                    "Aberto em",
                    "Responsável",
                ]
            ]
        ]
        for c in pa["casos_abertos"]:
            data.append(
                [
                    P(c["caso_id"]),
                    P(c["estado"]),
                    P(c["causa"]),
                    P(", ".join(c["programas"])),
                    P(", ".join(c["analitos"])),
                    P(c["resultados"]),
                    P(_date(c["aberto_em"])),
                    P(c["responsavel"] or "-"),
                ]
            )
        story.append(grid(data, [12, 28, 34, 50, 70, 18, 20, 41]))
    for key, label in (
        ("avaliacao_tecnica", "A aguardar decisão final após avaliação técnica"),
        ("falhas_sem_caso", "Falhas sem caso registado"),
    ):
        if pa[key]:
            story.append(P(f"<b>{label}</b>", small))
            data = [
                [
                    H(h)
                    for h in [
                        "Programa - ronda",
                        "Tratado em",
                        "Analito",
                        "Amostra",
                        "Equip.",
                        "Decisão",
                    ]
                ]
            ]
            for r in pa[key]:
                data.append(
                    [
                        P(f"{r['programa']} - {r['ronda']}"),
                        P(_date(r["data_tratamento"])),
                        P(r["analito"]),
                        P(r["amostra"]),
                        P(r["equipamento"] or "-"),
                        P(r["decisao"]),
                    ]
                )
            story.append(grid(data, [30, 22, 80, 20, 25, 96]))

    # 5. Elaboração e validação (sem espaço para assinatura — decisão de 20/12/2026)
    vt = Table(
        [
            [
                P(
                    f"<b>Elaborado em:</b> {_date(rep['elaborado_em'])} "
                    f"(gerado por {generated_by})",
                    body,
                ),
                P(f"<b>Validado por:</b> {rep['validado_por']}", body),
            ]
        ],
        colWidths=[width / 2, width / 2],
    )
    vt.setStyle(
        TableStyle(
            [("BOX", (0, 0), (-1, -1), 0.4, line), ("LINEBEFORE", (1, 0), (1, 0), 0.4, line)]
        )
    )
    story += [Spacer(1, 3 * mm), KeepTogether([vt])]

    # ---- Detalhe por ensaio ----
    for e in rep["ensaios"]:
        story += [
            PageBreak(),
            band(f"AVALIAÇÃO EXTERNA DA QUALIDADE - {rep['area']}", rep["mes_nome"]),
            Spacer(1, 2 * mm),
        ]
        hdr = [
            [
                H(h)
                for h in [
                    "Subárea",
                    "Cód.",
                    "Organizador",
                    "Programa",
                    "Ronda",
                    "Tratado em",
                    "Avaliados",
                    "Falhas",
                    "Pendentes",
                    "Não aval.",
                ]
            ],
            [
                P(e["subarea"], body),
                P(e["programa"], body),
                P(e["organizador"], body),
                P(e["programa_nome"], body),
                P(e["ronda"], body),
                P(_date(e["data_tratamento"]), body),
                P(e["avaliados"], body),
                P(e["falhas"], body),
                P(e["pendentes"], body),
                P(e["nao_avaliaveis"], body),
            ],
        ]
        story.append(grid(hdr, [30, 14, 26, 84, 15, 22, 21, 19, 21, 21]))

        # Características das amostras
        story.append(Paragraph("Amostras", h2))
        data = [[H("Amostra"), H("Características da amostra")]]
        for a in e["amostras"]:
            data.append(
                [
                    P(a["amostra"]),
                    P(a["caracteristicas"] or "não indicadas pelo organizador / por registar"),
                ]
            )
        story.append(grid(data, [20, 253]))

        # Resultados: Todos e Peer lado a lado
        story.append(Paragraph("Resultados", h2))
        head = [
            "Analito",
            "Amostra",
            "Equip.",
            "Unid.",
            "Resultado",
            "n",
            "Média",
            "SD",
            "SDI",
            "BIAS %",
            "Grupo peer",
            "n",
            "Média*",
            "SD",
            "SDI",
            "BIAS %",
            "Frente a",
            "ETa %",
            "Decisão",
        ]
        top = [
            "",
            "",
            "",
            "",
            "",
            "Todos os métodos",
            "",
            "",
            "",
            "",
            "Peer group (método)",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ]
        data = [[H(h) for h in top], [H(h) for h in head]]
        extra = [
            ("SPAN", (5, 0), (9, 0)),
            ("SPAN", (10, 0), (15, 0)),
            ("BACKGROUND", (0, 1), (-1, 1), soft),
            ("ALIGN", (4, 2), (15, -1), "RIGHT"),
        ]
        for i, r in enumerate(e["resultados"], start=2):
            t, p = r.get("todos") or {}, r.get("peer") or {}
            data.append(
                [
                    P(f"{r['analito']} ({r['codigo_edeia']})"),
                    P(r["amostra"]),
                    P(r["equipamento"] or "-"),
                    P(r["unidade"] or ""),
                    P(_result(r)),
                    P(t.get("n") or "-"),
                    P(_n(t.get("media"))),
                    P(_lit(t.get("sd_literal"))),
                    P(_n(t.get("sdi"), 2)),
                    P(_n(t.get("bias_pct"), 1)),
                    P(p.get("grupo") or "-", tiny),
                    P(p.get("n") or "-"),
                    P(_n(r.get("alvo_organizador"))),
                    P(_lit(p.get("sd_literal"))),
                    P(_n(p.get("sdi"), 2)),
                    P(_n(p.get("bias_pct"), 1)),
                    P(r["frente_a"] or "-"),
                    P(_n(r["eta_pct"], 1)),
                    P(r["decisao"]),
                ]
            )
            if r["frente_a"] == "todos":
                extra.append(("BACKGROUND", (5, i), (9, i), used))
            elif r["frente_a"] in ("peer", "só peer"):
                extra.append(("BACKGROUND", (10, i), (15, i), used))
            if r["falha_criterio"]:
                extra.append(("BACKGROUND", (18, i), (18, i), red))
            elif r["contagem"].startswith("pendente"):
                extra.append(("BACKGROUND", (18, i), (18, i), amber))
        story.append(
            grid(
                data,
                [32, 12, 14, 13, 15, 9, 13, 10, 10, 11, 24, 8, 13, 10, 10, 11, 11, 10, 27],
                extra,
            )
        )
        story.append(
            P(
                "Sombreado: grupo usado na decisão (coluna «Frente a»). * Média do peer = "
                "valor-alvo atribuído pelo organizador. BIAS e SDI do peer = publicados "
                "pelo organizador; de todos os métodos = calculados pela aplicação.",
                tiny,
            )
        )

        # Comparação entre equipamentos
        if e["comparacao_equipamentos"]:
            story += [
                CondPageBreak(30 * mm),
                Paragraph("Comparação entre equipamentos (critério: amplitude < 2/3 do ETa)", h2),
            ]
            data = [
                [
                    H(h)
                    for h in [
                        "Analito",
                        "Amostra",
                        "Valores por equipamento",
                        "Média",
                        "Amplitude %",
                        "Limite % (2/3 ETa)",
                        "Cumpre",
                    ]
                ]
            ]
            extra = []
            for i, c in enumerate(e["comparacao_equipamentos"], start=1):
                vals = "; ".join(f"{k}: {_n(v)}" for k, v in c["valores"].items())
                ok = c["cumpre"]
                data.append(
                    [
                        P(c["analito"]),
                        P(c["amostra"]),
                        P(vals),
                        P(_n(c["media"], 2)),
                        P(_n(c["amplitude_pct"], 1)),
                        P(_n(c["limite_pct"], 1)),
                        P("-" if ok is None else ("sim" if ok else "não")),
                    ]
                )
                if ok is False:
                    extra.append(("BACKGROUND", (6, i), (6, i), red))
            story.append(grid(data, [50, 18, 100, 22, 25, 30, 28], extra))

        # Falhas, comentários e ocorrências (como a p. 8 de 2023)
        commented = [r for r in e["resultados"] if r["comentarios"] and not r["falha_criterio"]]
        story += [CondPageBreak(25 * mm), Paragraph("Falhas e comentários", h2)]
        if e["falhas_lista"] or commented:
            data = [
                [
                    H(h)
                    for h in [
                        "Analito",
                        "Amostra",
                        "Equip.",
                        "Decisão",
                        "Causa",
                        "Justificação, acção decidida e comentários",
                        "Estado",
                    ]
                ]
            ]
            for f in e["falhas_lista"]:
                data.append(
                    [
                        P(f["analito"]),
                        P(f["amostra"]),
                        P(f["equipamento"] or "-"),
                        P("Falha"),
                        P(cause_text(f)),
                        P(failure_text(f)),
                        P(f["estado_caso"]),
                    ]
                )
            for r in commented:
                df = r.get("decisao_final") or {}
                txt = [c["texto"] for c in r["comentarios"]]
                if df.get("justificacao"):
                    txt.insert(0, f"Decisão final: {df['justificacao']}")
                data.append(
                    [
                        P(r["analito"]),
                        P(r["amostra"]),
                        P(r["equipamento"] or "-"),
                        P(r["decisao"]),
                        P("-"),
                        P(" · ".join(txt)),
                        P("-"),
                    ]
                )
            story.append(grid(data, [36, 14, 16, 26, 34, 125, 22]))
        else:
            story.append(P("Sem falhas nem comentários.", body))
        if e["ocorrencias"]:
            story.append(Paragraph("Ocorrências do ensaio", h2))
            data = [[H(h) for h in ["Tipo", "Efeito", "Descrição", "Registada por / em"]]]
            for o in e["ocorrencias"]:
                data.append(
                    [
                        P(o["tipo"]),
                        P(o["efeito"]),
                        P(o["texto"]),
                        P(f"{o['autor']} - {_date(o['em'])}"),
                    ]
                )
            story.append(grid(data, [35, 30, 163, 45]))

        # Critério e rastreabilidade
        story += [CondPageBreak(20 * mm), Paragraph("Critério aplicado e rastreabilidade", h2)]
        data = [
            [H("Critério de falha"), P("; ".join(e["criterios"]) or "-")],
            [H("Tabela de critérios"), P(", ".join(e["tabelas_criterios"]) or "-")],
            [H("Tabela de ETa"), P(", ".join(e["tabelas_eta"]) or "-")],
        ]
        data += [
            [H("Documento de origem"), P(f"{n} (SHA-256 {sha})", tiny)]
            for n, sha in e["documentos"]
        ]
        t = Table(data, colWidths=[40 * mm, 233 * mm])
        t.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.3, line),
                    ("BACKGROUND", (0, 0), (0, -1), soft),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(t)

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
    fill = PatternFill("solid", fgColor="F3F5F8")
    wrap = Alignment(wrap_text=True, vertical="top")

    def f(v: Any) -> Any:
        """Decimal → float (Excel guarda número; o valor exacto está na BD e no PDF)."""
        return float(v) if isinstance(v, Decimal) else v

    def sheet(title: str, cols: list[str], rows: list[list[Any]], widths: dict[int, int]) -> None:
        ws = wb.create_sheet(title)
        for j, h in enumerate(cols, start=1):
            c = ws.cell(1, j, h)
            c.font, c.fill = bold, fill
        for i, row in enumerate(rows, start=2):
            for j, v in enumerate(row, start=1):
                c = ws.cell(i, j, f(v))
                c.font = font
                if hasattr(v, "year") and not isinstance(v, str):
                    c.number_format = "DD/MM/YYYY"
        for j in range(1, len(cols) + 1):
            ws.column_dimensions[get_column_letter(j)].width = widths.get(j, 13)
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = ws.dimensions

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Rosto"
    ws["A1"] = f"Avaliação Externa da Qualidade - {rep['area']} - {rep['mes_nome']}"
    ws["A1"].font = Font(name="Arial", size=14, bold=True)
    row = 3
    for label, value in kpis(rep):
        ws.cell(row, 1, label).font = bold
        c = ws.cell(row, 2, value)
        c.font, c.alignment = font, Alignment(horizontal="right")
        row += 1
    ws.cell(row + 1, 1, counting_note(rep)).font = Font(name="Arial", size=9, italic=True)
    row += 3
    for w in rep["avisos"]:
        ws.cell(row, 1, "Atenção: " + w).font = Font(name="Arial", size=10, color="9C5700")
        row += 1
    ws.cell(row + 1, 1, f"Elaborado em {_date(rep['elaborado_em'])} (gerado por {generated_by})")
    ws.cell(row + 2, 1, f"Validado por: {rep['validado_por']}")
    ws.cell(row + 4, 1, f"{rep['versao']} - gerado em {datetime.now():%d/%m/%Y %H:%M}").font = Font(
        name="Arial", size=8, color="666666"
    )
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 18

    sheet(
        "Ensaios",
        [
            "Subárea",
            "Organizador",
            "Código",
            "Programa",
            "Ronda",
            "Data tratamento",
            "Resultados",
            "Avaliados",
            "Analitos",
            "Falhas do método",
            "% falhas",
            "Falhas não imputáveis",
            "Pendentes",
            "Não avaliáveis",
            "Outros fora",
            "Critério",
            "Tabela ETa",
        ],
        [
            [
                e["subarea"],
                e["organizador"],
                e["programa"],
                e["programa_nome"],
                e["ronda"],
                e["data_tratamento"],
                e["resultados_total"],
                e["avaliados"],
                e["analitos"],
                e["falhas"],
                e["pct_falhas"],
                e["falhas_nao_imputaveis"],
                e["pendentes"],
                e["nao_avaliaveis"],
                e["fora_outros"],
                "; ".join(e["criterios"]),
                ", ".join(e["tabelas_eta"]),
            ]
            for e in rep["ensaios"]
        ],
        {1: 16, 4: 36, 16: 60, 17: 30},
    )
    rows_out = []
    for e in rep["ensaios"]:
        for r in e["resultados"]:
            t, p = r.get("todos") or {}, r.get("peer") or {}
            rows_out.append(
                [
                    r["subarea"],
                    r["programa"],
                    r["ronda"],
                    r["data_tratamento"],
                    r["analito"],
                    r.get("analito_completo"),
                    r["codigo_edeia"],
                    r["amostra"],
                    r["caracteristicas"],
                    r["equipamento"],
                    r["unidade"],
                    r["operador"],
                    r["resultado"],
                    r["qualitativo"],
                    t.get("n"),
                    t.get("media"),
                    t.get("sd_literal"),
                    t.get("cv_pct"),
                    t.get("sdi"),
                    t.get("bias_pct"),
                    p.get("grupo"),
                    p.get("n"),
                    r["alvo_organizador"],
                    p.get("sd_literal"),
                    p.get("cv_pct"),
                    p.get("sdi"),
                    p.get("bias_pct"),
                    r["frente_a"],
                    r["eta_pct"],
                    r["decisao"],
                    r["contagem"],
                    r["justificacao"],
                    " · ".join(c["texto"] for c in r["comentarios"]),
                    (r.get("caso") or {}).get("id"),
                    r["documento"],
                ]
            )
    sheet(
        "Resultados",
        [
            "Subárea",
            "Programa",
            "Ronda",
            "Data tratamento",
            "Analito",
            "Analito (nome na aplicação)",
            "Código Edeia",
            "Amostra",
            "Características da amostra",
            "Equipamento",
            "Unidade",
            "Operador",
            "Resultado",
            "Qualitativo",
            "Todos n",
            "Todos média",
            "Todos SD",
            "Todos CV %",
            "Todos SDI (calc.)",
            "Todos BIAS % (calc.)",
            "Peer grupo",
            "Peer n",
            "Peer alvo",
            "Peer SD",
            "Peer CV %",
            "Peer SDI (publ.)",
            "Peer BIAS % (publ.)",
            "Frente a",
            "ETa %",
            "Decisão",
            "Contagem",
            "Justificação da decisão",
            "Comentários",
            "Caso",
            "Documento",
        ],
        rows_out,
        {5: 28, 6: 40, 9: 40, 21: 26, 30: 22, 32: 50, 33: 50, 35: 40},
    )
    sheet(
        "Falhas",
        [
            "Subárea",
            "Programa",
            "Ronda",
            "Data tratamento",
            "Analito",
            "Amostra",
            "Equipamento",
            "Resultado",
            "Unidade",
            "BIAS %",
            "ETa %",
            "SDI",
            "Frente a",
            "Imputável ao método",
            "Causa",
            "Subcategoria",
            "Justificação e acção",
            "Comentários",
            "Caso",
            "Estado",
        ],
        [
            [
                x["subarea"],
                x["programa"],
                x["ronda"],
                x["data_tratamento"],
                x["analito"],
                x["amostra"],
                x["equipamento"],
                x["resultado"],
                x["unidade"],
                x["bias_pct"],
                x["eta_pct"],
                x["sdi"],
                x["frente_a"],
                "sim" if x["imputavel_metodo"] else "não",
                x["causa"],
                x["subcategoria"],
                x["justificacao_accao"],
                " · ".join(x["comentarios"]),
                x["caso_id"],
                x["estado_caso"],
            ]
            for x in rep["falhas"]
        ],
        {5: 26, 15: 24, 17: 60, 18: 60},
    )
    sheet(
        "Entre equipamentos",
        [
            "Programa",
            "Ronda",
            "Analito",
            "Amostra",
            "Valores",
            "Média",
            "Amplitude %",
            "ETa %",
            "Limite % (2/3 ETa)",
            "Cumpre",
        ],
        [
            [
                e["programa"],
                e["ronda"],
                c["analito"],
                c["amostra"],
                "; ".join(f"{k}: {v}" for k, v in c["valores"].items()),
                c["media"],
                c["amplitude_pct"],
                c["eta_pct"],
                c["limite_pct"],
                "-" if c["cumpre"] is None else ("sim" if c["cumpre"] else "não"),
            ]
            for e in rep["ensaios"]
            for c in e["comparacao_equipamentos"]
        ],
        {3: 26, 5: 50},
    )
    pa = rep["pendentes_anteriores"]
    sheet(
        "Pendentes anteriores",
        [
            "Tipo",
            "Programa",
            "Ronda",
            "Data tratamento",
            "Analito",
            "Amostra",
            "Equipamento",
            "Decisão / estado",
            "Caso",
        ],
        [
            [
                "Avaliação técnica sem decisão final",
                r["programa"],
                r["ronda"],
                r["data_tratamento"],
                r["analito"],
                r["amostra"],
                r["equipamento"],
                r["decisao"],
                None,
            ]
            for r in pa["avaliacao_tecnica"]
        ]
        + [
            [
                "Falha sem caso",
                r["programa"],
                r["ronda"],
                r["data_tratamento"],
                r["analito"],
                r["amostra"],
                r["equipamento"],
                r["decisao"],
                None,
            ]
            for r in pa["falhas_sem_caso"]
        ]
        + [
            [
                "Caso em aberto",
                ", ".join(c["programas"]),
                "",
                None,
                ", ".join(c["analitos"]),
                "",
                "",
                c["estado"],
                c["caso_id"],
            ]
            for c in pa["casos_abertos"]
        ],
        {1: 32, 5: 30, 8: 26},
    )
    sheet(
        "Documentos",
        ["Programa", "Documento", "SHA-256"],
        [[d["programa"], d["nome"], d["sha256"]] for d in rep["documentos"]],
        {2: 60, 3: 70},
    )
    for wsx in wb.worksheets[1:]:
        for col in ("P", "AF", "AG"):
            for cell in wsx[col][1:]:
                cell.alignment = wrap
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
