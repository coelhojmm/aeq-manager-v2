# Sigma AEQ por falhas do método — implementação (19/12/2026)

Especificação: `docs/SIGMA_AEQ_ESPECIFICACAO.md` (José Coelho, v1.0, 18/12/2026).
Código: `backend/src/aeq/domain/sigma.py` (cálculo puro), `backend/src/aeq/services/sigma_report.py`
(selecção, classificação, agregação, CSV/Excel), API `GET /api/sigma`, `/api/sigma.csv`,
`/api/sigma.xlsx` (`desde`, `ate`, `dimensao` = analito | equipamento | analito_equipamento |
programa, `programa` e `analito` repetíveis); ecrã «Sigma AEQ» (`frontend/src/views/Sigma.tsx`,
`frontend/src/charts/SigmaCharts.tsx`).

## 1. Mapeamento especificação → dados do projecto (verificado)
| Especificação | Projecto |
| --- | --- |
| Identificador estável da resposta | `result_key` (organizador/programa, ronda, amostra, analito, equipamento quando o organizador aceita uma resposta por analisador — L77) |
| Versão válida à data de corte | `v_result_current` + decisão `is_current`; reimportações e rectificações não multiplicam |
| Vários grupos de comparação | uma só resposta; peer/todos são referências da mesma decisão |
| Data institucional | «data de tratamento» do ensaio (decisão de 16/12/2026); ensaios sem data não entram e são listados |
| Data de corte | `calculado_em` (o cálculo usa sempre o estado vigente da base) |
| T (tratadas) | todas as respostas do período **excepto não submetidas** |
| N | respostas avaliadas com decisão concluída sobre o método (tabela abaixo) |
| F | falhas com causa **analítica/metodológica** registada no caso |

## 2. Classificação (secção 4)
| Situação | T | N | F |
| --- | --- | --- | --- |
| Aceitável (critério do CORE, incl. decisão final após avaliação técnica) | ✓ | ✓ | 0 |
| «Falha» + causa analítica/metodológica | ✓ | ✓ | 1 |
| «Falha» + causa administrativa ou externa (José, 18/12: não imputável ao método) | ✓ | ✓ | 0, contada à parte |
| «Falha» + causa por classificar (caso sem categoria ou sem caso) | ✓ | — | **pendente** |
| «Falha» + causa indeterminada | ✓ | — | excluída (sem decisão sobre o método) |
| Requer avaliação técnica sem decisão final | ✓ | — | pendente |
| Não avaliável, educativa, excluída por ocorrência, por avaliar | ✓ | — | excluída (motivo) |
| Não submetida | — | — | — |

Identidade verificada em cada cálculo: **T = N + pendentes + excluídas** (um motivo por resposta).

## 3. Divergência com o indicador vigente (quantificada; o vigente NÃO foi alterado)
O relatório por período conta as falhas **por classificar** como falha do método (assinaladas).
O Sigma, como pede a especificação, deixa-as **pendentes, fora de N**. Na base de demonstração (2025):

| | Relatório por período | Sigma |
| --- | --- | --- |
| Denominador | 434 avaliados | N = 427 (T = 446) |
| Falhas | 7 (todas por classificar) | F = 0; 12 pendentes (7 falhas por classificar + 5 avaliação técnica) |
| Resultado | 1,6 % | «sem falhas em 427», **provisório** |

Ou seja: enquanto as falhas de TnT e leucócitos não tiverem causa registada, o Sigma não as conta.
O ecrã e o Excel mostram esta reconciliação.

## 4. Cálculo (secção 5) e IC (secção 7)
σ = 1,5 − Φ⁻¹(F/N), sem arredondamento intermédio; F = 0 ou F = N → Sigma pontual nulo (sem teto de
6 σ, sem 0,5 falhas). IC de Wilson bilateral 95 %, sem correcção de continuidade, transformado por
ordem inversa. Verificado nos testes contra todos os valores da especificação (0/0, 0/12, 1/12,
1/100, 10/1000, 100/10000, 2/100, 10/10, inválidas, 25 000 DPMO = 3,45996, 3,4 DPMO ≈ 6 σ) e contra
uma implementação independente (bissecção sobre erfc).

**IC só para conjuntos de UM analito** (grupos por analito ou analito × equipamento, ou o total com
filtro de um analito). Para agregados de vários analitos/critérios o IC é omitido com o motivo
(pressupostos binomiais, secção 7). Agregação sempre ΣF/ΣN.

## 5. Apresentação (secção 8)
- Resumo no formato da especificação (Sigma, F/N, %, DPMO, IC, cobertura, pendentes, excluídas,
  provisório/final).
- Taxa de falhas por mês com F/N por baixo de cada mês; «sem dados» ≠ zero falhas; a linha não
  atravessa meses sem dados; IC por mês só com um analito.
- Sigma por grupo com IC (forest plot); zero falhas = só o intervalo com limite superior infinito;
  grelha neutra (sem estados de desempenho).
- Escala de conversão % → Sigma (log) com os valores de conferência e as estimativas actuais.
- Lista de respostas com classe e motivo; o filtro «Só falhas» restringe só a lista.
- CSV (uma linha por resposta, com o resumo em cabeçalho) e Excel (resumo, grupos, série mensal,
  respostas). PDF: ainda não (pode entrar na primeira página do relatório por período).

## 6. Questões em aberto (para José)
1. «Decisão concluída sobre o método» = **causa registada no caso** (não exige caso fechado). Confirmar.
2. Falhas administrativas/externas: em N sem falha (coerente com 18/12). A especificação separa o
   caso «erro que impede avaliar o resultado original» (fora de N); hoje não há campo para o distinguir.
3. Causa indeterminada fica fora de N (especificação). Confirmar.
4. IC omitido em agregados de vários analitos: confirmar ou definir quando é defensável.
5. Janela móvel de 12 meses para séries pequenas: por implementar.
6. Indicadores complementares (inaceitáveis pelo organizador, omissões, ensaios afectados): por
   implementar; exigem denominadores próprios.
