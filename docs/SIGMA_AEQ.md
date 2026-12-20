# Sigma AEQ por falhas do método — implementação (19/12/2026)

Especificação: `docs/SIGMA_AEQ_ESPECIFICACAO.md` (José Coelho, v1.0, 18/12/2026).
Código: `backend/src/aeq/domain/sigma.py` (cálculo puro), `backend/src/aeq/services/sigma_report.py`
(selecção, classificação, agregação, CSV/Excel), API `GET /api/sigma`, `/api/sigma.csv`,
`/api/sigma.xlsx` (`desde`, `ate`, `programa` repetível); ecrã «Sigma AEQ» (`frontend/src/views/Sigma.tsx`,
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

**Âmbito — decisão de José Coelho (19/12/2026):** o Sigma calcula-se só para conjuntos com N
elevado: **global** (todos os analitos) e **por subárea** (química, imunologia, hematologia…).
**Nunca por analito nem por equipamento** (N demasiado baixo, IC demasiado largo); para esses
usa-se «Desempenho (Pareto)», com a taxa e o IC da taxa.

**Subárea:** área do analito no programa (`scheme_analyte.area`, carregada da aplicação anterior
com `analitos-programa`); na falta, a área do programa (`scheme.area`), com «Química Clínica» =
«Química». Sem nenhuma das duas → «(sem subárea)». Na demo: Química (L2 e 2 analitos de L13/L15),
Imunologia (L13, L15), Hematologia (L77).

**IC** de Wilson 95 % no global, por subárea e por mês, sempre acompanhado da nota de pressupostos
(secção 7): independência e probabilidade comum não são garantidas (rondas, amostras, calibrações,
critérios diferentes entre analitos); o IC é aproximado e não serve para afirmar diferenças
significativas entre subáreas ou períodos. Agregação sempre ΣF/ΣN.

## 5. Apresentação (secção 8)
- Resumo no formato da especificação (Sigma, F/N, %, DPMO, IC, cobertura, pendentes, excluídas,
  provisório/final).
- Taxa de falhas por mês com F/N por baixo de cada mês; «sem dados» ≠ zero falhas; a linha não
  atravessa meses sem dados; IC por mês só com um analito.
- Sigma global e por subárea com IC (forest plot); zero falhas = só o intervalo com limite superior
  infinito; grelha neutra (sem estados de desempenho).
- Escala de conversão % → Sigma (log) com os valores de conferência e as estimativas actuais.
- Lista de respostas com classe e motivo; o filtro «Só falhas» restringe só a lista.
- CSV (uma linha por resposta, com subárea e o resumo em cabeçalho) e Excel (resumo, subáreas,
  série mensal, respostas). PDF: ainda não (pode entrar na primeira página do relatório por período).

## 6. Decisões de José Coelho (19/12/2026)
1. Uma falha entra em N quando o caso tem **causa registada** (não exige caso fechado). ✔
2. Causa **indeterminada** fica fora de N. ✔
3. Sigma **só global e por subárea**; nunca por analito ou equipamento. ✔

## 7. Questões em aberto
1. Falhas administrativas/externas: em N sem falha (coerente com 18/12). A especificação separa o
   caso «erro que impede avaliar o resultado original» (fora de N); hoje não há campo para o distinguir.
2. Subáreas: confirmar a lista (vem da aplicação anterior) e se «Imunologia» deve separar-se de «Química».
3. Janela móvel de 12 meses e Sigma no PDF do relatório por período: por implementar.
4. Indicadores complementares (inaceitáveis pelo organizador, omissões, ensaios afectados): por
   implementar; exigem denominadores próprios.

## Limite do Plano de AEQ (pedido de 20/12/2026)

Pedido de José Coelho: o Plano de AEQ do laboratório admite no máximo **4 % de falhas do método**.
Na escala do indicador isto dá **σ = 1,5 − Φ⁻¹(0,04) = 1,5 + 1,751 = 3,25 σ**.

* Onde está o valor: `config/sigma/limite_plano.json` (`pct_falhas_max`). Só se guarda a
  percentagem. O Sigma mínimo calcula-se no servidor com a mesma conversão do indicador
  (`load_plan_limit` em `services/sigma_report.py`), por isso os dois limites nunca se desalinham.
  Se o ficheiro não existir, não aparece linha nenhuma. Com Docker, o ficheiro vai dentro da
  imagem: depois de o alterar é preciso reconstruir a API.
* Onde aparece: linha tracejada «Limite do Plano AEQ» no gráfico da taxa mensal (4 %) e no
  gráfico do Sigma por subárea (3,25 σ). O resumo (ecrã, CSV e Excel) também traz uma linha
  com o limite. A API devolve `limite_plano` (`pct_falhas_max`, `sigma_min`, `rotulo`, `fonte`).
* Leitura: a linha é uma referência e os pontos não mudam de cor por a passarem. Num mês com
  N pequeno, uma só falha leva a taxa acima de 4 % (por exemplo 1/20 = 5 %), por isso é preciso
  olhar para o F/N e para o IC antes de concluir.
