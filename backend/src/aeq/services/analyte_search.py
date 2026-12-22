"""Índice da pesquisa de analitos do cabeçalho (pedido de José Coelho, 22/12/2026).

Responde à pergunta habitual das auditorias: «mostre-me os 2 ou 3 últimos ensaios do analito X»,
sem ser preciso saber em que programa está. Só leitura: não calcula nem altera decisões.
"""

from __future__ import annotations

from typing import Any

import psycopg

from aeq.services.hypotheses import round_key

# Do mais grave para o menos grave: a ronda mostra a decisão mais grave das suas amostras.
SEVERITY = ("falha", "avaliacao_tecnica", "pendente_eta", "nao_avaliavel", "aceitavel")


def search_index(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """Analitos com resultados (com a última ronda) e analitos só inscritos em programas."""
    names = conn.execute(
        """
        SELECT a.code, a.name, c.sigla,
               array_agg(DISTINCT r.provider_analyte) FILTER (WHERE r.provider_analyte IS NOT NULL)
        FROM aeq.analyte a
        JOIN aeq.v_decision_current d ON d.analyte_code = a.code
        JOIN aeq.raw_result r ON r.id = d.raw_result_id
        LEFT JOIN aeq.core_analysis c ON c.edeia_code = a.code::text
        GROUP BY a.code, a.name, c.sigla ORDER BY a.name
        """
    ).fetchall()
    rounds = conn.execute(
        """
        SELECT d.analyte_code, s.code, d.round_label,
               array_agg(DISTINCT coalesce(
                   (SELECT tr.final_outcome FROM aeq.v_technical_review_current tr
                     WHERE tr.decision_id = d.decision_id), d.outcome))
        FROM aeq.v_decision_current d JOIN aeq.scheme s ON s.id = d.scheme_id
        GROUP BY 1, 2, 3
        """
    ).fetchall()
    by_analyte: dict[int, list[tuple[str, str, list[str]]]] = {}
    for code, scheme, label, outcomes in rounds:
        by_analyte.setdefault(int(code), []).append((str(scheme), str(label), list(outcomes)))

    found = []
    for code, name, sigla, provider_names in names:
        mine = by_analyte.get(int(code), [])
        last = max(mine, key=lambda r: (round_key(r[1]), r[0])) if mine else None
        found.append(
            {
                "code": int(code),
                "name": str(name),
                "sigla": sigla,
                "nomes_organizador": provider_names or [],
                "programas": sorted({r[0] for r in mine}),
                "ultima": None
                if last is None
                else {
                    "programa": last[0],
                    "ronda": last[1],
                    "decisao": next((o for o in SEVERITY if o in last[2]), "nao_avaliavel"),
                },
            }
        )

    enrolled = conn.execute(
        """
        SELECT x.edeia_code, min(x.parameter),
               array_agg(DISTINCT coalesce(s.code, s.org_code, s.name))
        FROM aeq.scheme_analyte x JOIN aeq.scheme s ON s.id = x.scheme_id
        WHERE x.active AND s.active
          AND NOT EXISTS (SELECT 1 FROM aeq.v_decision_current d
                          WHERE d.analyte_code::text = x.edeia_code)
        GROUP BY x.edeia_code ORDER BY 2, 1
        """
    ).fetchall()
    return {
        "com_resultados": found,
        "sem_resultados": [
            {"code": str(c), "name": str(n), "programas": list(p)} for c, n, p in enrolled
        ],
    }
