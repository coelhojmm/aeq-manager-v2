# Desempenho global e Pareto de falhas (ponto 4 dos pedidos de 18/12/2026)

Separador **«Desempenho (Pareto)»**; API `GET /api/desempenho` e `GET /api/desempenho.xlsx`
(`desde`, `ate`, `dimensao` = `analito` | `equipamento` | `analito_equipamento`, `programa` repetível).
Código: `backend/src/aeq/services/performance.py`; ecrã: `frontend/src/views/Performance.tsx`.

## Contagem
É a **mesma do relatório por período** (`period_report`), linha a linha (campos `no_denominador`
e `falha_metodo`), para que ecrã, relatório e Pareto nunca divirjam:
- período pela **data de tratamento** do ensaio; ensaios sem data não entram e são listados;
- **N** = resultados avaliados (não avaliáveis, pendentes de avaliação técnica sem decisão final,
  educativos, não submetidos e excluídos por ocorrência ficam fora);
- **F** = falhas do método (técnicas e por classificar); administrativas/externas contadas à parte
  («não imputáveis»).

## O que se mostra e porquê
| Elemento | Razão |
| --- | --- |
| **F/N e taxa %**, nunca só a contagem | contagens absolutas favorecem analitos com mais resultados |
| **IC de Wilson 95 %** | com N pequeno a taxa é instável; Wilson comporta-se bem com F = 0 e N pequeno (Brown, Cai & DasGupta, *Stat Sci* 2001;16:101–133) |
| **% acumulada** das falhas | leitura de Pareto: poucos grupos concentram a maioria das falhas |
| **\|BIAS\|/ETa** (mediana e máximo, N > ETa) | quanto do erro admissível se consome, mesmo sem falha; > 1 não é, por si, falha (consenso exige também \|SDI\|) |
| **Anos lado a lado** | nunca empilhados, para não esconder a tendência |

Ordenação: falhas (desc.), taxa (desc.), mediana \|BIAS\|/ETa (desc.).

## Equipamento
- Resolvido (L77) → n.º interno (CRL-…).
- Não resolvido (L2, L15, L13) → modelo declarado no relatório, já corrigido pelo alias
  (`e602` → `e801`), normalizado (`cobas e801` = `e801`) e marcado «(modelo declarado)»: pode
  juntar vários módulos iguais até existir a tabela analito × módulo.

## Limitações (interpretação)
- Uma taxa alta com N pequeno não prova pior desempenho: ler sempre o IC.
- O ETa é o da tabela vigente na avaliação (versionada); reavaliar com nova tabela altera \|BIAS\|/ETa.

## Mapas de calor (22/12/2026)
Duas vistas no mesmo separador; API `GET /api/mapa-calor/global` (`desde`, `ate`, `programa`) e
`GET /api/mapa-calor/anual` (`ensaio`). Código: `backend/src/aeq/services/heatmap.py`,
`frontend/src/views/Heatmap.tsx`, classes de cor em `frontend/src/charts/heat.ts`.

- **Visão global:** subárea > analito × equipamento, no período do Pareto (data de tratamento).
- **Evolução anual:** analito × **ano de referência** do ensaio (o definido para o estudo anual:
  uma ronda de Dezembro tratada em Janeiro conta no ano a que se refere). O Pareto usa a data de
  tratamento, por isso os totais por ano podem diferir nesses casos.
- **Célula:** F/N; a cor segue a taxa em classes fixas (0; ≤ 10; ≤ 25; ≤ 50; > 50 %). Opção
  secundária «Consumo do ETa»: mediana de \|BIAS\|/ETa. As classes são convenções de leitura,
  não limites de aceitação.
- **Sem dados ≠ 0 falhas:** célula tracejada quando não há resultados; contorno quando só há
  pendentes, não avaliáveis ou excluídos. Nunca se mostram valores simulados.
- **Subprogramas** (L2 e L2.1) aparecem juntos, com uma linha por programa/analito: a Lp(a) em
  mg/L e em nmol/L não é uma série contínua.
- **Amostras repetidas:** se a mesma amostra foi medida em vários equipamentos (L77), avisa-se que
  os resultados não são independentes e que o IC de Wilson subestima a incerteza.
