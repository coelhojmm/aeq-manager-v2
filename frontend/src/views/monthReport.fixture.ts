// Dados de demonstração (julho de 2025, L77 25/6), reduzidos, gerados pela API; nomes de ficheiro fictícios.
import type { MonthReport } from '../api'
const RAW = 
{
 "versao": "relatorio-mensal/2",
 "titulo": "Avaliação Externa da Qualidade — Relatório mensal",
 "ano": 2025,
 "mes": 7,
 "mes_nome": "julho de 2025",
 "desde": "2025-07-01",
 "ate": "2025-07-31",
 "area": "CORE",
 "validado_por": "José Coelho",
 "elaborado_em": "2026-12-20",
 "resumo": {
  "area": "CORE",
  "responsavel": "José Coelho",
  "elaborado_em": "2026-12-20",
  "desde": "2025-07-01",
  "ate": "2025-07-31",
  "programas": [],
  "analitos_filtro": [],
  "resultados_avaliados": 60,
  "analitos_avaliados": 10,
  "aceitaveis": 56,
  "falhas": 4,
  "falhas_nao_imputaveis": 0,
  "avaliacao_tecnica": 0,
  "analitos_com_falha": 1,
  "pct_falhas": "6.7",
  "falhas_por_causa": {
   "analiticas": 0,
   "administrativas": 0,
   "externas": 0,
   "indeterminadas": 0,
   "por_classificar": 4
  },
  "falhas_administrativas_sem_resultado": 0,
  "nao_avaliaveis": 0,
  "por_avaliar": 0,
  "educativos": 0,
  "nao_submetidos": 0,
  "excluidos_ocorrencia": 0,
  "ensaios_sem_data_tratamento": [],
  "versao": "relatorio-periodo/1",
  "ensaios_tratados": 1
 },
 "ensaios": [
  {
   "subareas": [
    "Hematologia"
   ],
   "subarea": "Hematologia",
   "organizador": "LABQUALITY",
   "programa": "L77",
   "programa_nome": "Basic blood count, 2-level samples",
   "ronda": "25/6",
   "data_tratamento": "2025-07-16",
   "resultados_total": 60,
   "avaliados": 60,
   "analitos": 10,
   "falhas": 4,
   "pct_falhas": "6.7",
   "falhas_nao_imputaveis": 0,
   "pendentes": 0,
   "nao_avaliaveis": 0,
   "fora_outros": 0,
   "criterios": [
    "VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0 (p < 0,01)."
   ],
   "tabelas_eta": [
    "eta_limites_2026-12-17_v2.csv"
   ],
   "tabelas_criterios": [
    "criterios_desempenho_2026-12-17.csv"
   ],
   "documentos": [
    [
     "relatorio_exemplo.pdf",
     "0000000000000000000000000000000000000000000000000000000000000000"
    ]
   ],
   "ocorrencias": [],
   "amostras": [
    {
     "amostra": "S001",
     "caracteristicas": null
    },
    {
     "amostra": "S002",
     "caracteristicas": null
    }
   ],
   "resultados": [
    {
     "result_key_id": 190,
     "programa": "L77",
     "programa_nome": "Basic blood count, 2-level samples",
     "organizador": "LABQUALITY",
     "ronda": "25/6",
     "data_tratamento": "2025-07-16",
     "amostra": "S001",
     "codigo_edeia": 101503,
     "analito": "CHGM (componente do hemograma 503)",
     "equipamento": "CRL-511",
     "equipamento_modelo": "XR-10",
     "equipamento_relatorio": "XR1 - 13034",
     "operador": "=",
     "resultado": "346.0",
     "qualitativo": null,
     "unidade": "g/l",
     "alvo": "354.6",
     "alvo_organizador": "354.3",
     "bias_pct": "-2.425267907501410039481105471",
     "eta_pct": "6.0",
     "sdi": "-0.5548387096774193548387096774",
     "frente_a": "todos",
     "decisao": "Aceitável",
     "contagem": "avaliado",
     "no_denominador": true,
     "falha_metodo": false,
     "justificacao": "|SDI| 0.55 ≤ 3.0",
     "causa": null,
     "documento": "relatorio_exemplo.pdf",
     "documento_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
     "subarea": "Hematologia",
     "peer": {
      "grupo": "Sysmex XR",
      "n": "6",
      "media": "354.3",
      "sd": "5.3",
      "sd_literal": "5.3",
      "cv_pct": "1.5",
      "bias_pct": "-2.4",
      "sdi": "-1.58"
     },
     "todos": {
      "grupo": "All methods",
      "n": "450",
      "media": "354.6",
      "sd": "15.5",
      "sd_literal": "15.5",
      "cv_pct": "4.4",
      "bias_pct": "-2.425267907501410039481105471",
      "sdi": "-0.5548387096774193548387096774"
     },
     "criterio": "VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0 (p < 0,01).",
     "tabela_eta": "eta_limites_2026-12-17_v2.csv",
     "tabela_criterios": "criterios_desempenho_2026-12-17.csv",
     "decisao_final": null,
     "comentarios": [],
     "caso": null,
     "caracteristicas": null,
     "falha_criterio": false
    },
    {
     "result_key_id": 210,
     "programa": "L77",
     "programa_nome": "Basic blood count, 2-level samples",
     "organizador": "LABQUALITY",
     "ronda": "25/6",
     "data_tratamento": "2025-07-16",
     "amostra": "S001",
     "codigo_edeia": 101503,
     "analito": "CHGM (componente do hemograma 503)",
     "equipamento": "CRL-512",
     "equipamento_modelo": "XR-10",
     "equipamento_relatorio": "XR2 - 13036",
     "operador": "=",
     "resultado": "351.0",
     "qualitativo": null,
     "unidade": "g/l",
     "alvo": "354.6",
     "alvo_organizador": "354.3",
     "bias_pct": "-1.015228426395939086294416244",
     "eta_pct": "6.0",
     "sdi": "-0.2322580645161290322580645161",
     "frente_a": "todos",
     "decisao": "Aceitável",
     "contagem": "avaliado",
     "no_denominador": true,
     "falha_metodo": false,
     "justificacao": "|SDI| 0.23 ≤ 3.0",
     "causa": null,
     "documento": "relatorio_exemplo.pdf",
     "documento_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
     "subarea": "Hematologia",
     "peer": {
      "grupo": "Sysmex XR",
      "n": "6",
      "media": "354.3",
      "sd": "5.3",
      "sd_literal": "5.3",
      "cv_pct": "1.5",
      "bias_pct": "-0.9",
      "sdi": "-0.63"
     },
     "todos": {
      "grupo": "All methods",
      "n": "450",
      "media": "354.6",
      "sd": "15.5",
      "sd_literal": "15.5",
      "cv_pct": "4.4",
      "bias_pct": "-1.015228426395939086294416244",
      "sdi": "-0.2322580645161290322580645161"
     },
     "criterio": "VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0 (p < 0,01).",
     "tabela_eta": "eta_limites_2026-12-17_v2.csv",
     "tabela_criterios": "criterios_desempenho_2026-12-17.csv",
     "decisao_final": null,
     "comentarios": [],
     "caso": null,
     "caracteristicas": null,
     "falha_criterio": false
    },
    {
     "result_key_id": 178,
     "programa": "L77",
     "programa_nome": "Basic blood count, 2-level samples",
     "organizador": "LABQUALITY",
     "ronda": "25/6",
     "data_tratamento": "2025-07-16",
     "amostra": "S001",
     "codigo_edeia": 368,
     "analito": "Leucócitos",
     "equipamento": "CRL-511",
     "equipamento_modelo": "XR-10",
     "equipamento_relatorio": "XR1 - 13034",
     "operador": "=",
     "resultado": "5.7",
     "qualitativo": null,
     "unidade": "10^9/l",
     "alvo": "9.0",
     "alvo_organizador": "7.5",
     "bias_pct": "-36.66666666666666666666666667",
     "eta_pct": "7.7",
     "sdi": "-8.25",
     "frente_a": "todos",
     "decisao": "Falha",
     "contagem": "avaliado",
     "no_denominador": true,
     "falha_metodo": true,
     "justificacao": "|BIAS| 36.67% > ETa 7.7% e |SDI| 8.25 > 3.0",
     "causa": null,
     "documento": "relatorio_exemplo.pdf",
     "documento_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
     "subarea": "Hematologia",
     "peer": {
      "grupo": "Sysmex XR",
      "n": "6",
      "media": "7.5",
      "sd": "1.2",
      "sd_literal": "1.2",
      "cv_pct": "15.8",
      "bias_pct": "-23.6",
      "sdi": "-1.50"
     },
     "todos": {
      "grupo": "All methods",
      "n": "456",
      "media": "9.0",
      "sd": "0.4",
      "sd_literal": "0.4",
      "cv_pct": "4.4",
      "bias_pct": "-36.66666666666666666666666667",
      "sdi": "-8.25"
     },
     "criterio": "VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0 (p < 0,01).",
     "tabela_eta": "eta_limites_2026-12-17_v2.csv",
     "tabela_criterios": "criterios_desempenho_2026-12-17.csv",
     "decisao_final": null,
     "comentarios": [],
     "caso": null,
     "caracteristicas": null,
     "falha_criterio": true
    }
   ],
   "comparacao_equipamentos": [
    {
     "analito": "CHGM (componente do hemograma 503)",
     "codigo_edeia": 101503,
     "amostra": "S001",
     "unidade": "g/l",
     "valores": {
      "CRL-511": "346.0",
      "CRL-512": "351.0",
      "CRL-513": "361.0"
     },
     "media": "352.6666666666666666666666667",
     "amplitude_pct": "4.253308128544423440453686200",
     "eta_pct": "6.0",
     "limite_pct": "4.000000000000000000000000000",
     "cumpre": false
    },
    {
     "analito": "Eritrócitos",
     "codigo_edeia": 525,
     "amostra": "S001",
     "unidade": "10^12/l",
     "valores": {
      "CRL-511": "4.69",
      "CRL-512": "4.75",
      "CRL-513": "4.62"
     },
     "media": "4.686666666666666666666666667",
     "amplitude_pct": "2.773826458036984352773826458",
     "eta_pct": "6.6",
     "limite_pct": "4.400000000000000000000000000",
     "cumpre": true
    }
   ],
   "falhas_lista": [
    {
     "result_key_id": 178,
     "subarea": "Hematologia",
     "programa": "L77",
     "ronda": "25/6",
     "data_tratamento": "2025-07-16",
     "analito": "Leucócitos",
     "codigo_edeia": 368,
     "amostra": "S001",
     "equipamento": "CRL-511",
     "resultado": "5.7",
     "operador": "=",
     "qualitativo": null,
     "unidade": "10^9/l",
     "bias_pct": "-36.66666666666666666666666667",
     "eta_pct": "7.7",
     "sdi": "-8.25",
     "frente_a": "todos",
     "imputavel_metodo": true,
     "causa": "por classificar",
     "subcategoria": null,
     "justificacao_accao": "",
     "comentarios": [],
     "caso_id": null,
     "estado_caso": "sem caso"
    }
   ]
  }
 ],
 "falhas": [
  {
   "result_key_id": 178,
   "subarea": "Hematologia",
   "programa": "L77",
   "ronda": "25/6",
   "data_tratamento": "2025-07-16",
   "analito": "Leucócitos",
   "codigo_edeia": 368,
   "amostra": "S001",
   "equipamento": "CRL-511",
   "resultado": "5.7",
   "operador": "=",
   "qualitativo": null,
   "unidade": "10^9/l",
   "bias_pct": "-36.66666666666666666666666667",
   "eta_pct": "7.7",
   "sdi": "-8.25",
   "frente_a": "todos",
   "imputavel_metodo": true,
   "causa": "por classificar",
   "subcategoria": null,
   "justificacao_accao": "",
   "comentarios": [],
   "caso_id": null,
   "estado_caso": "sem caso"
  },
  {
   "result_key_id": 198,
   "subarea": "Hematologia",
   "programa": "L77",
   "ronda": "25/6",
   "data_tratamento": "2025-07-16",
   "analito": "Leucócitos",
   "codigo_edeia": 368,
   "amostra": "S001",
   "equipamento": "CRL-512",
   "resultado": "7.1",
   "operador": "=",
   "qualitativo": null,
   "unidade": "10^9/l",
   "bias_pct": "-21.11111111111111111111111111",
   "eta_pct": "7.7",
   "sdi": "-4.75",
   "frente_a": "todos",
   "imputavel_metodo": true,
   "causa": "por classificar",
   "subcategoria": null,
   "justificacao_accao": "",
   "comentarios": [],
   "caso_id": null,
   "estado_caso": "sem caso"
  }
 ],
 "falhas_sem_caso": 4,
 "pendentes_anteriores": {
  "avaliacao_tecnica": [],
  "falhas_sem_caso": [
   {
    "result_key_id": 238,
    "subarea": "Hematologia",
    "programa": "L77",
    "ronda": "25/3",
    "data_tratamento": "2025-04-15",
    "analito": "Leucócitos",
    "amostra": "S001",
    "equipamento": "CRL-511",
    "decisao": "Falha"
   },
   {
    "result_key_id": 258,
    "subarea": "Hematologia",
    "programa": "L77",
    "ronda": "25/3",
    "data_tratamento": "2025-04-15",
    "analito": "Leucócitos",
    "amostra": "S001",
    "equipamento": "CRL-512",
    "decisao": "Falha"
   }
  ],
  "casos_abertos": [
   {
    "caso_id": 1,
    "estado": "em investigação",
    "causa": "por classificar",
    "aberto_em": "2026-12-17T22:09:50.436393+00:00",
    "responsavel": null,
    "programas": [
     "L13 25/1",
     "L13 25/2"
    ],
    "analitos": [
     "Troponina T - cTnT (hs)"
    ],
    "resultados": 4
   }
  ]
 },
 "amostras_sem_caracteristicas": [
  "L77 25/6 S001",
  "L77 25/6 S002"
 ],
 "avisos": [
  "4 falha(s) do mês sem caso registado: a causa, a justificação e a acção estão por registar."
 ],
 "documentos": [],
 "indicadores": [
  [
   "Ensaios tratados",
   "1"
  ],
  [
   "Resultados avaliados",
   "60"
  ],
  [
   "Analitos avaliados",
   "10"
  ],
  [
   "Falhas do método",
   "4"
  ],
  [
   "% falhas",
   "6,7 %"
  ],
  [
   "Analitos com falha",
   "1"
  ],
  [
   "Pendentes (aval. técnica)",
   "0"
  ],
  [
   "Não avaliáveis",
   "0"
  ],
  [
   "Falhas administrativas / externas",
   "0 / 0"
  ]
 ],
 "nota": "Período: 01/07/2025 a 31/07/2025, pela data de tratamento de cada ensaio. % falhas = falhas do método ÷ resultados avaliados. As falhas administrativas e externas contam nos avaliados mas não como falha do método. Fora do denominador: 0 não avaliáveis, 0 pendentes de avaliação técnica, 0 por avaliar, 0 educativos, 0 não submetidos, 0 excluídos por ocorrência."
}

// Campos extra da API (não usados no ecrã) ficam fora do tipo.
export const MONTH_REPORT = RAW as unknown as MonthReport
