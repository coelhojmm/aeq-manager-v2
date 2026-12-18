"""Hipóteses de causa para um resultado em falha (pedido de 18/12/2026, desenho aprovado).

Regras DETERMINÍSTICAS e transparentes: cada hipótese diz que regra disparou e os números que
a sustentam. A app NUNCA preenche a causa sozinha; o utilizador pode usar uma hipótese como
ponto de partida, editá-la, e ela fica marcada como «sugerida pela app».

Ordem de investigação (lógica habitual em AEQ): primeiro excluir erros administrativos e
limitações da própria avaliação; depois distinguir erro sistemático de aleatório; por fim,
localizar (equipamento, nível de concentração, envio).

Os limiares (ex.: ≥ 4 resultados seguidos com o mesmo sinal) são PROPOSTAS a validar pelo
responsável; estão em constantes no topo para serem fáceis de rever. As contas usam vírgula
flutuante porque são heurísticas de apoio, não decisões: nunca alteram a decisão gravada.

Função pura: recebe as linhas de resultado (formato de /api/resultados, com
``decision_target``) do mesmo programa e devolve a lista de hipóteses para ``target_id``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from typing import Any

SAME_SIGN_MIN = 4  # resultados seguidos (mesmo equipamento) com o mesmo sinal do BIAS
DRIFT_MIN_ROUNDS = 4  # rondas para avaliar deriva monótona
UNIT_FACTORS = (10.0, 100.0, 1000.0)
UNIT_TOLERANCE = 0.10  # razão resultado/alvo a ±10 % de um factor de 10
SIMILAR_REL = 0.30  # «semelhante» = diferença relativa ≤ 30 %
MIN_N = 10  # grupo mínimo do Plano de AEQ (4.1)

RELEVANT = {"falha", "avaliacao_tecnica"}


@dataclass(frozen=True)
class Hypothesis:
    regra: int
    tipo: str  # administrativa | avaliacao | sistematico | aleatorio | localizacao
    titulo: str
    hipotese: str
    evidencia: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _f(v: object) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(str(v))
    except ValueError:
        return None


def round_key(label: str) -> tuple[int, int, str]:
    """Ordem das rondas «AA/n» (25/2 antes de 25/11); outros rótulos ficam no fim, por texto."""
    head, _, tail = label.partition("/")
    if head.isdigit() and tail.isdigit():
        return (int(head), int(tail), "")
    return (9999, 0, label)


def _pct(v: float) -> str:
    return f"{v:+.1f} %".replace(".", ",")


def _num(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def suggest(rows: Sequence[Mapping[str, Any]], target_id: int) -> list[Hypothesis]:
    by_id = {int(r["result_key_id"]): r for r in rows}
    cur = by_id.get(target_id)
    if cur is None:
        raise KeyError(target_id)
    out: list[Hypothesis] = []
    value = _f(cur.get("value_numeric"))
    target = _f(cur.get("decision_target", cur.get("target_numeric")))
    bias = _f(cur.get("bias_pct"))
    eta = _f(cur.get("eta_pct"))
    inst = cur.get("instrument")
    analyte = cur["analyte_code"]
    rnd = cur["round_label"]
    censored = cur.get("operator") not in (None, "=")

    same_analyte = [r for r in rows if r["analyte_code"] == analyte]
    same_round = [r for r in same_analyte if r["round_label"] == rnd]
    same_inst = sorted(
        (r for r in same_analyte if r.get("instrument") == inst),
        key=lambda r: (round_key(r["round_label"]), r["sample_label"]),
    )

    # 1. Unidades / transcrição: resultado ≈ 10^k × alvo.
    if value and target and not censored:
        ratio = value / target
        for k in UNIT_FACTORS:
            for fac, txt in ((k, f"{_num(k)}×"), (1 / k, f"1/{_num(k)}")):
                if abs(ratio / fac - 1) <= UNIT_TOLERANCE:
                    out.append(
                        Hypothesis(
                            1,
                            "administrativa",
                            "Possível erro de unidades ou de transcrição",
                            "Confirmar unidades, factor de conversão e transcrição do resultado "
                            "(falha administrativa, não imputável ao método).",
                            [f"Resultado {_num(value)} ≈ {txt} o alvo {_num(target)}"],
                        )
                    )

    # 2. Troca de amostras: o resultado cumpre o alvo de OUTRA amostra da mesma ronda.
    if value is not None and eta and not censored:
        for o in same_round:
            if o is cur or o.get("instrument") != inst or o["sample_label"] == cur["sample_label"]:
                continue
            ot = _f(o.get("decision_target", o.get("target_numeric")))
            if (
                ot
                and target
                and abs(ot - target) / target > eta / 100
                and (abs(value - ot) / ot * 100 <= eta / 2)
            ):
                out.append(
                    Hypothesis(
                        2,
                        "administrativa",
                        "Possível troca de amostras",
                        "Verificar a identificação das amostras na recepção, reconstituição e "
                        "registo (falha administrativa, não imputável ao método).",
                        [
                            f"{cur['sample_label']}: {_num(value)} está a "
                            f"{_pct((value - ot) / ot * 100)} do alvo de {o['sample_label']} "
                            f"({_num(ot)}), dentro de ETa/2"
                        ],
                    )
                )
                break

    # 3. Limitação da própria avaliação.
    lim: list[str] = []
    if cur.get("decision_group") == "todos":
        lim.append("decisão frente a «todos os métodos» (peer insuficiente)")
    n = cur.get("group_n")
    if n is not None and int(n) < MIN_N:
        lim.append(f"grupo de comparação com n={n} < {MIN_N}")
    lim += [str(f) for f in (cur.get("comparison_flags") or []) if "CV%" in str(f)]
    if lim:
        out.append(
            Hypothesis(
                3,
                "avaliacao",
                "Limitação da avaliação",
                "Rever a validade da comparação (grupo, homogeneidade dos métodos, "
                "comutabilidade) antes de imputar a falha ao método.",
                lim,
            )
        )

    # Sequência do mesmo equipamento até à ronda actual (inclusive).
    upto = [r for r in same_inst if round_key(r["round_label"]) <= round_key(rnd)]
    biases = [(r, b) for r in upto if (b := _f(r.get("bias_pct"))) is not None]

    # 4. Erro sistemático: mesmo sinal em ≥ SAME_SIGN_MIN resultados seguidos.
    if bias:
        streak: list[tuple[Mapping[str, Any], float]] = []
        for r, b in reversed(biases):
            if b * bias > 0:
                streak.append((r, b))
            else:
                break
        if len(streak) >= SAME_SIGN_MIN:
            vals = sorted(b for _, b in streak)
            med = (
                vals[len(vals) // 2]
                if len(vals) % 2
                else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
            )
            n_rounds = len({r["round_label"] for r, _ in streak})
            sign = "positivo" if bias > 0 else "negativo"
            where = f" no {inst}" if inst else ""
            out.append(
                Hypothesis(
                    4,
                    "sistematico",
                    "Erro sistemático persistente",
                    "Rever calibração, lotes de reagente e calibrador, e a diferença do método "
                    "face ao grupo de comparação (incluindo a comutabilidade da amostra).",
                    [
                        f"{len(streak)} resultados seguidos ({n_rounds} rondas) com BIAS "
                        f"{sign}{where}, até {rnd}",
                        f"Mediana do BIAS nesses resultados: {_pct(med)}",
                    ],
                )
            )

    # 5. Deriva: média do BIAS por ronda monótona nas últimas DRIFT_MIN_ROUNDS rondas.
    per_round: dict[str, list[float]] = {}
    for r, b in biases:
        per_round.setdefault(r["round_label"], []).append(b)
    seq = [sum(v) / len(v) for _, v in sorted(per_round.items(), key=lambda kv: round_key(kv[0]))]
    last = seq[-DRIFT_MIN_ROUNDS:]
    if eta and len(last) == DRIFT_MIN_ROUNDS:
        steps = [b - a for a, b in pairwise(last)]
        if (all(s > 0 for s in steps) or all(s < 0 for s in steps)) and abs(
            last[-1] - last[0]
        ) >= eta / 2:
            out.append(
                Hypothesis(
                    5,
                    "sistematico",
                    "Deriva progressiva",
                    "Rever calibração recente, estabilidade/degradação do reagente e "
                    "manutenção do equipamento.",
                    ["BIAS médio por ronda: " + " → ".join(_pct(v) for v in last)],
                )
            )

    # 6. Erro proporcional vs constante (amostras da mesma ronda e equipamento).
    pairs = []
    for o in same_round:
        if o.get("instrument") != inst:
            continue
        ov, ot = _f(o.get("value_numeric")), _f(o.get("decision_target", o.get("target_numeric")))
        if ov is not None and ot:
            pairs.append((o["sample_label"], ot, ov - ot, (ov - ot) / ot * 100))
    if len(pairs) >= 2 and eta:
        lo, hi = min(pairs, key=lambda p: p[1]), max(pairs, key=lambda p: p[1])
        if hi[1] / lo[1] >= 1.5 and max(abs(lo[3]), abs(hi[3])) > eta / 2:
            ev = [
                f"{p[0]}: alvo {_num(round(p[1], 3))}, diferença {_num(round(p[2], 3))}, "
                f"BIAS {_pct(p[3])}"
                for p in (lo, hi)
            ]
            if lo[3] * hi[3] > 0 and _similar(lo[3], hi[3]):
                out.append(
                    Hypothesis(
                        6,
                        "sistematico",
                        "Erro proporcional",
                        "BIAS% semelhante a concentrações diferentes: rever a calibração "
                        "(inclinação) e o calibrador.",
                        ev,
                    )
                )
            elif lo[2] * hi[2] > 0 and _similar(lo[2], hi[2]):
                out.append(
                    Hypothesis(
                        6,
                        "sistematico",
                        "Erro constante",
                        "Diferença absoluta semelhante a concentrações diferentes: rever "
                        "branco, zero da calibração e interferências.",
                        ev,
                    )
                )

    # 7/8. Comparação entre equipamentos na mesma ronda e amostra.
    others = [
        (o.get("instrument"), b)
        for o in same_round
        if o["sample_label"] == cur["sample_label"]
        and o.get("instrument") != inst
        and (b := _f(o.get("bias_pct"))) is not None
    ]
    amp_txt: list[str] = []
    if others and value is not None and eta:
        vals_s = [value] + [
            v
            for o in same_round
            if o["sample_label"] == cur["sample_label"]
            and o.get("instrument") != inst
            and (v := _f(o.get("value_numeric"))) is not None
        ]
        mean = sum(vals_s) / len(vals_s)
        if mean:
            amp = (max(vals_s) - min(vals_s)) / mean * 100
            amp_txt = [
                f"Amplitude entre equipamentos {_num(round(amp, 1))} % "
                f"(critério < 2/3 ETa = {_num(round(eta * 2 / 3, 2))} %)"
            ]
    if others and bias is not None and eta:
        if abs(bias) > eta and all(abs(b) <= eta for _, b in others):
            out.append(
                Hypothesis(
                    7,
                    "localizacao",
                    "Problema específico do equipamento",
                    f"Só o {inst} falha nesta amostra: rever calibração, manutenção e "
                    "registos do módulo.",
                    [f"{inst}: {_pct(bias)}"] + [f"{i}: {_pct(b)}" for i, b in others] + amp_txt,
                )
            )
        elif all(b * bias > 0 for _, b in others) and all(
            abs(b) > eta / 2 for _, b in [(inst, bias), *others]
        ):
            out.append(
                Hypothesis(
                    8,
                    "localizacao",
                    "Causa comum a todos os equipamentos",
                    "Todos os equipamentos desviam no mesmo sentido: rever reagente, "
                    "calibrador ou método comum, ou a comutabilidade da amostra.",
                    [f"{inst}: {_pct(bias)}"] + [f"{i}: {_pct(b)}" for i, b in others] + amp_txt,
                )
            )

    # 9. Falha isolada: histórico estável e restantes amostras da ronda aceitáveis.
    hist = [r for r in same_inst if r["round_label"] != rnd]
    rest = [r for r in same_round if r is not cur and r.get("instrument") == inst]
    if (
        len(hist) >= 3
        and all(r.get("outcome") == "aceitavel" for r in hist)
        and all(r.get("outcome") == "aceitavel" for r in rest)
        and not any(h.regra in (4, 5) for h in out)
    ):
        out.append(
            Hypothesis(
                9,
                "aleatorio",
                "Falha isolada",
                "Histórico estável: considerar erro aleatório ou pré-analítico "
                "(reconstituição, homogeneização, estabilidade, pipetagem).",
                [f"{len(hist)} resultados anteriores aceitáveis"]
                + ([f"{len(rest)} outra(s) amostra(s) da ronda aceitável(eis)"] if rest else []),
            )
        )

    # 10. Falha só no nível baixo ou só no alto.
    lvl = [
        (r, t)
        for r in same_round
        if r.get("instrument") == inst
        and (t := _f(r.get("decision_target", r.get("target_numeric"))))
    ]
    if len(lvl) >= 2:
        lvl.sort(key=lambda p: p[1])
        failing = [r for r, _ in lvl if r.get("outcome") in RELEVANT]
        if failing == [lvl[0][0]] and cur is lvl[0][0]:
            out.append(
                Hypothesis(
                    10,
                    "localizacao",
                    "Falha só no nível baixo",
                    "Rever imprecisão perto do limite de quantificação e o branco.",
                    [f"{cur['sample_label']} é a amostra de menor concentração e a única em falha"],
                )
            )
        elif failing == [lvl[-1][0]] and cur is lvl[-1][0]:
            out.append(
                Hypothesis(
                    10,
                    "localizacao",
                    "Falha só no nível alto",
                    "Rever linearidade, diluição automática e efeito de arrastamento.",
                    [f"{cur['sample_label']} é a amostra de maior concentração e a única em falha"],
                )
            )

    # 11. Vários analitos do mesmo envio (e equipamento, se houver) em falha.
    co = sorted(
        {
            str(r.get("analyte_name") or r["analyte_code"])
            for r in rows
            if r["round_label"] == rnd
            and r["analyte_code"] != analyte
            and r.get("outcome") == "falha"
            and (inst is None or r.get("instrument") == inst)
        }
    )
    if co:
        out.append(
            Hypothesis(
                11,
                "localizacao",
                "Outras falhas no mesmo envio",
                "Considerar problema comum: transporte/conservação ou reconstituição das "
                "amostras do envio, ou estado do equipamento nesse dia.",
                [f"Também em falha na ronda {rnd}: " + ", ".join(co)],
            )
        )
    return out


def _similar(a: float, b: float) -> bool:
    m = max(abs(a), abs(b))
    return m > 0 and abs(abs(a) - abs(b)) / m <= SIMILAR_REL


def as_dicts(hs: Iterable[Hypothesis]) -> list[dict[str, Any]]:
    return [h.as_dict() for h in hs]
