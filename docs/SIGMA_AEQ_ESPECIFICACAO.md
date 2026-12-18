# AEQ Manager 2.0 | Sigma por falhas observadas em AEQ

**Laboratório Central – Core Laboratorial**  
Especificação técnico-científica para o Claude · Proposta v1.0 · 18 de dezembro de 2026

## 1. Pedido ao Claude

Integra no AEQ Manager o indicador **Sigma AEQ por falhas do método**. Usa a contagem de defeitos e a conversão DPMO → Sigma na escala de curto prazo publicada por Westgard. Preserva a percentagem de falhas já usada nos relatórios, a avaliação original do organizador, os critérios internos do CORE e o histórico de investigações.

Começa por verificar no repositório como a aplicação identifica uma resposta, qual a data a que a atribui, como apura as falhas do método e como conta as respostas tratadas. Compara estas definições com a proposta abaixo. Documenta divergências e quantifica o efeito nos totais antes de propor qualquer alteração aos indicadores existentes. Se os dados só permitirem identificar resultados inaceitáveis, mantém o indicador de falhas do método indisponível e identifica a informação em falta. Podes desenvolver e testar o cálculo com dados sintéticos.

**Pergunta a que o indicador responde**

> Em cada conjunto de respostas avaliáveis de AEQ, com que frequência se confirmou uma falha do método e a que nível Sigma corresponde essa frequência?

O Sigma é uma nova expressão da frequência observada. A passagem de 1,00% de falhas para 3,83 σ mantém a mesma informação sobre a frequência. O número de observações, a gravidade, a causa e a recorrência acrescentam informação essencial à decisão.

## 2. O que sustenta a escolha

Westgard apresenta a contagem de defeitos como uma das vias para obter Sigma. Em *Sigma-metrics of Lab Processes, 2012*, aplica-a a indicadores de AEQ, incluindo resultados inaceitáveis, participações em falta e erros recorrentes, apresentados separadamente. A tabela de Westgard distingue duas escalas com uma diferença de 1,5 σ [1–3].

**Decisão proposta para o CORE.** Aplicar a mesma transformação a um evento mais específico, a falha confirmada do método. A definição do evento e da população é uma escolha institucional. Não se deve atribuir a Westgard a definição local de falha, os critérios do CORE ou um mínimo obrigatório de respostas.

A fórmula analítica `(ETa% − |bias%|) / CV%` avalia a capacidade do procedimento analítico face a uma especificação. Fica fora deste cálculo. O viés, o CV, o erro total admissível, o desvio percentual, o SDI e o z-score continuam disponíveis para interpretar resultados e investigar causas. Nenhum destes valores entra diretamente na conversão da frequência de falhas em Sigma.

Um Sigma AEQ de 3,83 indica uma frequência observada próxima de 1% nas oportunidades definidas. Seria incorreto inferir que 1% dos resultados de doentes estão errados, que o método tem capacidade analítica de 3,83 σ ou que se deve escolher determinada regra de CIQ.

## 3. O que conta como uma oportunidade

Para este indicador, cada **resposta individual de AEQ com avaliação válida e decisão concluída sobre o método** representa uma oportunidade binária. A pergunta é se ocorreu uma falha do método nessa resposta. Cada oportunidade contribui com zero ou uma falha.

Verifica primeiro se existe um identificador estável da resposta. Na sua ausência, valida uma chave que distinga laboratório ou inscrição, organizador, programa, ronda, amostra, analito e, quando aplicável, sistema analítico com resposta autónoma. Identifica explicitamente qualquer repetição que o programa avalie em separado.

- Uma ronda com 3 amostras e 10 analitos origina 30 oportunidades se houver 30 respostas distintas e avaliáveis.
- Se o mesmo resultado aparecer em três grupos de comparação, mantém uma oportunidade. Os grupos constituem referências para a mesma resposta.
- Dois equipamentos originam duas oportunidades apenas quando produzem duas respostas independentes na submissão e na avaliação. Uma única resposta associada a dois equipamentos conta uma vez no total. Se a atribuição for ambígua, identifica-a quando houver filtro por equipamento.
- Vários alertas, várias causas, reimportações de PDF, retificações e notas de investigação sobre a mesma resposta não multiplicam oportunidades. Usa a versão válida à data de corte e conserva o histórico.
- Uma causa comum que comprometa cinco respostas distintas pode gerar cinco falhas e uma investigação. A contagem de casos, ações corretivas ou ensaios afetados deve permanecer separada.

A escolha de uma oportunidade por resposta aplica-se a este evento específico. Um processo com várias oportunidades de defeito por unidade exigiria a identificação prévia de cada oportunidade e do respetivo denominador. Multiplicar o denominador pelo número de métricas disponíveis inflacionaria o Sigma.

## 4. Como classificar as respostas

Conserva três informações distintas por resposta. Regista a avaliação do organizador, o estado atribuído pelo CORE e a conclusão sobre a causa. Um resultado inaceitável pode decorrer, por exemplo, da transcrição, do material, de uma questão do organizador ou de um problema analítico [4]. A investigação permite distingui-los.

| Situação à data de corte | Entra em N? | Soma a F? | Tratamento |
|---|---|---|---|
| Avaliação válida concluída sem falha do método | Sim | 0 | Conservar o critério aplicado |
| Falha do método confirmada pela decisão válida do CORE | Sim | 1 | Ligar à decisão e à evidência |
| Apenas erro administrativo e resultado analítico original recuperado e validado sem falha | Sim | 0 | Contabilizar o erro administrativo em separado |
| Erro de transcrição que impede avaliar o resultado original | Não | — | Excluir com motivo e registar o erro administrativo |
| Falha do método e erro processual ambos demonstrados | Sim | 1 | Registar os dois eventos nas respetivas categorias |
| Resultado crítico, inaceitável ou em alerta com decisão pendente sobre o método | Não, por agora | — | Mostrar como pendente e assinalar o resumo provisório |
| Sem avaliação válida, amostra anulada ou causa inconclusiva sem decisão sobre o método | Não | — | Explicitar o motivo |
| Resposta não enviada | Não | — | Avaliar a participação face às respostas previstas |

Uma avaliação válida pode resultar de uma regra institucional aprovada ou de revisão documentada. Não exigir uma investigação manual de rotina para todos os resultados conformes. Não converter automaticamente `CRÍTICO`, `ATENÇÃO`, um determinado |z|, uma métrica ausente ou um valor nulo em falha ou sucesso. A falta de z-score, por si só, também não invalida uma avaliação qualitativa válida.

Mantém a taxonomia aprovada. Se a aplicação distinguir falha de execução, falha de reagente e falha intrínseca do método, documenta quais pertencem ao numerador. Quando não houver correspondência inequívoca, apresenta as categorias separadas até validação. O fecho de uma ação corretiva não apaga uma falha que ocorreu.

### Preservar o denominador do relatório

- **T** representa o total de respostas enviadas ou tratadas segundo a definição histórica do relatório. Verifica se os dois termos têm o mesmo significado no projeto.
- **N** representa as respostas únicas avaliáveis quanto ao método e com decisão concluída.
- **F** representa as respostas de N com falha do método confirmada.

Se a percentagem histórica já usar exatamente F e N, usa essa mesma fração, antes de arredondar. Se usar F/T com T diferente de N, preserva a percentagem institucional e apresenta F/N com legenda própria. Verifica também a identidade das respostas, porque totais iguais podem encobrir conjuntos diferentes. Não alterar retroativamente relatórios aprovados.

Quando T abranger todas as respostas únicas recebidas no mesmo âmbito, mostrar a cobertura N/T, o número de pendentes e as restantes exclusões. Reconciliar T = N + pendentes + outras exclusões, com um único motivo principal por exclusão. As ocorrências administrativas podem sobrepor-se a estas categorias. As omissões de envio ficam fora de T se T representar respostas recebidas. Só calcular a participação se existir uma lista fiável das respostas previstas.

## 5. Cálculo e convenção de reporte

Com N > 0, usar a fração p = F/N, sem arredondamento intermédio.

| Medida | Cálculo |
|---|---|
| Proporção de falhas ou DPO | p = F/N |
| Percentagem de falhas | 100 × p |
| Defeitos por milhão de oportunidades | DPMO = 1 000 000 × p |
| Proporção sem falha do método | 1 − p |
| Equivalente normal sem deslocamento | Z = Φ⁻¹(1 − p) |
| **Sigma AEQ por falhas** | **σ = Φ⁻¹(1 − p) + 1,5 = 1,5 − Φ⁻¹(p)** |

Φ⁻¹ é o quantil da distribuição normal padrão. As duas últimas expressões têm valor finito apenas para 0 < p < 1. A transformação usa uma única cauda da distribuição. Uma falha pode ocorrer por desvio positivo ou negativo. Como ambos os sentidos já foram contados em F, dividir p por dois seria incorreto.

O termo +1,5 permite reproduzir a coluna *Sigma Short Term* da tabela de Westgard [2]. É uma convenção de apresentação. Não mede uma deriva de 1,5 desvios-padrão no CORE. Um relatório mensal e um relatório anual usam a mesma escala. Não adicionar 1,5 uma segunda vez a um valor obtido diretamente dessa coluna.

**Conferência em Excel**, com nomes internacionais das funções, F em A2 e N em B2, para 0 < F < N

```excel
=1.5-NORM.S.INV(A2/B2)
```

Em português, a designação da função e os separadores podem variar com a configuração. Para 25 000 DPMO, usar 1,5 − Φ⁻¹(0,025) = 3,45996. Esta verificação deteta uma possível perda do sinal negativo na transcrição de fórmulas.

| Falhas observadas | DPMO | Sigma com +1,5 |
|---:|---:|---:|
| 10,00% | 100 000 | 2,78 |
| 6,68072% | 66 807,2 | 3,00 |
| 5,00% | 50 000 | 3,14 |
| 3,00% | 30 000 | 3,38 |
| 2,00% | 20 000 | 3,55 |
| 1,00% | 10 000 | 3,83 |
| 0,62097% | 6 209,7 | 4,00 |
| 0,10% | 1 000 | 4,59 |
| 0,02326% | 232,6 | 5,00 |
| 0,00034% | 3,4 | 6,00 |

A tabela serve para conferir conversões. Os valores 3, 4, 5 e 6 não definem automaticamente níveis de aceitação para a AEQ. Por exemplo, 3 σ nesta escala representa cerca de 6,68% de falhas. O CORE terá de avaliar se essa frequência é aceitável para a finalidade em causa.

## 6. Exemplo de relatório mensal

Exemplo fictício com 104 respostas únicas tratadas. Há 98 respostas avaliadas sem falha do método, 2 falhas confirmadas do método, 2 erros administrativos que impediram avaliar o método e 2 investigações pendentes.

| Indicador | Resultado |
|---|---:|
| Respostas tratadas | 104 |
| Respostas avaliáveis com decisão | 100 |
| Cobertura | 96,15% |
| Falhas do método | 2 |
| Falhas administrativas | 2 |
| Investigações pendentes | 2 |
| Percentagem sobre todas as tratadas, se esta for a definição histórica | 2/104 = 1,92% |
| Percentagem sobre as avaliáveis | 2/100 = 2,00% |
| DPMO | 20 000 |
| Z sem deslocamento | 2,05375 |
| **Sigma AEQ por falhas do método** | **3,55 σ** |

**Texto sugerido para o relatório**

> Em 100 respostas avaliáveis, confirmaram-se duas falhas do método (2,00%), equivalentes a 20 000 DPMO e a 3,55 σ. A avaliação abrangeu 100 das 104 respostas tratadas. Dois erros administrativos impediram a avaliação do método e duas investigações permanecem em aberto. O resultado é provisório.

Se as duas investigações concluírem pela existência de falha do método, a nova fração será 4/102. Se ambas afastarem essa hipótese com avaliação válida, será 2/102. As decisões devem atualizar a análise do período de origem e preservar a versão anterior do relatório.

## 7. Como interpretar poucos resultados e zero falhas

Em AEQ, um analito pode ter apenas algumas respostas por ano. Apresentar sempre F/N. Proponho acompanhar a proporção de falhas com o **intervalo de confiança bilateral de 95% de Wilson**, sem correção de continuidade, em linha com o exemplo de José Coelho [5, 6]. Trata-se de uma opção estatística para o projeto. Não usar o intervalo simétrico de Wald, sobretudo perto de zero.

Se o intervalo da proporção for [L, U], transformar os limites por ordem inversa, porque o Sigma diminui à medida que a frequência de falhas aumenta.

**IC 95% de Sigma** = [1,5 − Φ⁻¹(U), 1,5 − Φ⁻¹(L)]

| Falhas / respostas | Taxa | IC 95% da taxa | Sigma | IC 95% de Sigma |
|---:|---:|---:|---:|---:|
| 1/12 | 8,33% | 1,49% a 35,39% | 2,88 | 1,87 a 3,67 |
| 1/100 | 1,00% | 0,18% a 5,45% | 3,83 | 3,10 a 4,42 |
| 10/1 000 | 1,00% | 0,54% a 1,83% | 3,83 | 3,59 a 4,05 |
| 100/10 000 | 1,00% | 0,82% a 1,21% | 3,83 | 3,75 a 3,90 |

A mesma estimativa de 3,83 σ tem precisões muito diferentes. Ao comparar analitos, verifica N, o intervalo, a composição das rondas e os critérios aplicados. Uma única falha clinicamente relevante merece investigação mesmo quando o agregado é favorável.

### Situações especiais

| Situação | Apresentação | Dados numéricos |
|---|---|---|
| N = 0 e F = 0 | Sem respostas avaliáveis | Taxa, DPMO, Sigma e IC nulos |
| F = 0 e N > 0 | Sem falhas observadas em N respostas | Taxa e DPMO iguais a zero. Sigma pontual nulo. Mostrar IC da taxa |
| F = N e N > 0 | Todas as respostas avaliáveis com falha | Taxa de 100% e 1 000 000 DPMO. Sigma pontual nulo. Mostrar IC da taxa |
| F < 0, N < 0, F > N ou contagens inválidas | Erro de integridade | Recusar o cálculo e identificar a origem |

**Exemplo com zero falhas.** Em 0/12, o IC de Wilson bilateral de 95% da taxa vai de 0% a 24,25%. Em 0/1 000, vai de 0% a 0,38%. O primeiro conjunto deixa em aberto uma frequência de falhas muito maior. Atribuir 6 σ aos dois conjuntos apagaria essa diferença. No detalhe técnico, os extremos inferiores dos intervalos transformados são, respetivamente, 2,20 e 4,17 σ. Estes limites pertencem a intervalos bilaterais e não representam estimativas pontuais.

Evitar valores artificiais como 0,5 falha, um teto automático de 6 σ ou um número mínimo universal de respostas. Para uma série pequena, complementar o período selecionado com uma janela móvel de 12 meses claramente identificada, desde que os critérios e os processos sejam comparáveis.

**Pressupostos.** Wilson é uma aproximação binomial que pressupõe oportunidades independentes e probabilidade de falha comum. Respostas da mesma ronda, amostra ou calibração podem estar correlacionadas. Se o conjunto for heterogéneo ou houver dependência relevante, manter F/N e Sigma como descrição do conjunto, identificar a limitação e omitir o IC inferencial agregado até existir um modelo adequado. Não inferir diferenças significativas entre equipamentos por simples comparação dos valores pontuais.

## 8. Agregação, filtros e apresentação

1. Selecionar o universo por período de referência, área, organizador, programa, ensaio, amostra, analito, método ou equipamento. Usar a data institucional da ronda ou resposta, de acordo com o contrato vigente. Guardar a data de corte da avaliação em separado.
2. Resolver versões e duplicações. Aplicar a classificação à data de corte e obter os conjuntos de respostas elegíveis, pendentes e excluídas.
3. Contar F e N no mesmo universo. Um filtro visual «Só falhas» deve restringir a lista de detalhe sem eliminar as respostas sem falha do denominador. Se o utilizador selecionar um subtipo de falha, identificar o evento alternativo e manter a população exposta a esse evento.
4. Recalcular a fração para cada grupo e para o total. Em grupos disjuntos, usar ΣF/ΣN. Em grupos sobrepostos, reconstruir o conjunto de respostas únicas. Nunca calcular a média dos Sigmas ou a média simples das percentagens dos grupos.
5. Manter as comparações entre organizadores identificadas como descritivas quando existirem critérios, materiais ou grupos de referência diferentes. Sinalizar alterações na composição ou nas regras entre períodos.

**Exemplo de agregação.** No primeiro mês há 1/20 (3,14 σ). No segundo, 1/80 (3,74 σ). O bimestre soma 2/100 e resulta em 3,55 σ. A média dos dois Sigmas daria 3,44 σ e não representa o conjunto.

### Aplicação na interface e nos relatórios

No resumo mensal, semestral ou anual, conservar as contagens de respostas, falhas do método, falhas administrativas e ensaios com falha. Acrescentar um indicador com acesso ao detalhe. No exemplo do ponto 6, se os pressupostos binomiais forem defensáveis, apresentar assim o resumo.

> **Sigma AEQ por falhas do método · 3,55 σ**  
> 2 falhas em 100 respostas avaliáveis · 2,00% · 20 000 DPMO  
> IC 95% de Sigma de 2,98 a 4,04 · Wilson · escala +1,5  
> Cobertura de 100/104 · 2 pendentes · 2 excluídas · Provisório

No gráfico temporal, mostrar a taxa de falhas e o denominador de cada período. Disponibilizar Sigma e IC no detalhe. Distinguir visualmente períodos sem dados de períodos com zero falhas e evitar unir pontos de Sigma indisponíveis. Não converter automaticamente o valor Sigma nos estados de desempenho do CORE.

Do resumo deve ser possível chegar às respostas incluídas, aos motivos de exclusão, à avaliação original, à decisão e ao documento de origem. Exportar os mesmos valores e definições para PDF e CSV. Reservar espaço para os indicadores do organizador e processuais, se forem pedidos e houver denominadores próprios.

| Indicador complementar | Evento | Oportunidade |
|---|---|---|
| Resultados inaceitáveis pelo organizador | Resposta classificada como inaceitável pela regra do programa | Resposta com avaliação válida desse organizador |
| Omissões de envio | Resposta obrigatória não enviada no prazo segundo a regra aprovada | Resposta obrigatória prevista |
| Ensaios afetados | Ensaio com pelo menos uma falha do tipo selecionado | Ensaio elegível distinto |

Estas frequências respondem a perguntas diferentes. Para implementar a presente versão basta o indicador de falhas do método e a preservação das contagens existentes.

## 9. Implementação de referência em Python

Concentrar o cálculo no domínio científico do backend. A API, a interface e os relatórios devem consumir o mesmo resultado. Os nomes abaixo são ilustrativos. Confirmar o esquema, as vistas, a lógica de relatórios e o contrato FastAPI reais antes de os utilizar. O exemplo assume que o processo de seleção e de classificação já forneceu F e N válidos e únicos.

```python
from math import sqrt
from statistics import NormalDist

NORMAL = NormalDist()
SHIFT = 1.5

def sigma_aeq(f: int, n: int, *, binomial_ok: bool) -> dict:
    if type(f) is not int or type(n) is not int or not 0 <= f <= n:
        raise ValueError("Contagens inválidas para Sigma AEQ")

    result = dict(failures=f, opportunities=n, shift=SHIFT,
                  status="no_data", p=None, percent=None, dpmo=None,
                  z=None, sigma=None, ci_method=None, ci_p=None, ci_sigma=None)
    if n == 0:
        return result

    p = f / n
    result.update(p=p, percent=100 * p, dpmo=1_000_000 * p)
    if f == 0:
        result["status"] = "zero_failures"
    elif f == n:
        result["status"] = "all_failures"
    else:
        z = -NORMAL.inv_cdf(p)
        result.update(status="estimated", z=z, sigma=z + SHIFT)

    if binomial_ok:
        q = NORMAL.inv_cdf(0.975)
        den = 1 + q*q/n
        centre = (p + q*q/(2*n)) / den
        half = q * sqrt(p*(1-p)/n + q*q/(4*n*n)) / den
        lo = 0.0 if f == 0 else max(0.0, centre - half)
        hi = 1.0 if f == n else min(1.0, centre + half)
        # Um extremo sem valor finito é representado por None.
        lower = SHIFT - NORMAL.inv_cdf(hi) if hi < 1 else None
        upper = SHIFT - NORMAL.inv_cdf(lo) if lo > 0 else None
        result.update(ci_method="wilson_95_two_sided", ci_p=[lo, hi],
                      ci_sigma=[lower, upper])
    return result
```

O estado de cálculo é independente do estado da revisão. Guardar também no resultado do serviço a versão do indicador, a origem dos critérios, a data de corte, os filtros, os totais tratados, os pendentes, as exclusões por motivo, a cobertura e o estado provisório ou final. Se o IC for omitido, indicar porquê. Usar nulos JSON para valores indisponíveis. Arredondar só na apresentação. Para taxas muito pequenas, aumentar as casas decimais ou usar DPMO para não apresentar uma falha real como 0,00%.

## 10. Critérios de aceitação para o Claude

- Confirmar o mapeamento entre dados do projeto, população, decisão e contagens. Demonstrar a reconciliação com o relatório de base e listar ambiguidades sem inventar classificações.
- Verificar os casos 0/0, 0/12, 1/12, 1/100, 10/1 000, 2/100, 10/10 e contagens inválidas. Validar o sinal com 25 000 DPMO e a escala com 3,4 DPMO ≈ 6 σ. Comparar valores internos com uma implementação independente antes de arredondar.
- Provar que, para N fixo e 0 < F < N, aumentar F reduz o Sigma. A mesma proporção com maior N deve manter o Sigma e estreitar o intervalo binomial.
- Testar uma ronda com vários analitos, um resultado com dois grupos de pares, uma reimportação, uma retificação, uma falha com vários alertas e uma causa comum a várias respostas.
- Demonstrar o tratamento de erro administrativo, decisão pendente, causa indefinida, resultado qualitativo válido, dado em falta e conflito entre avaliação do organizador e decisão do CORE.
- Confirmar que «Só falhas» não converte artificialmente o indicador em 100% de falhas. Verificar os totais com filtros combinados, as janelas temporais e a igualdade entre API, ecrã, PDF e CSV.
- Documentar as definições no catálogo de métricas do projeto. Entregar os ficheiros alterados, testes executados, exemplo de saída e questões científicas ainda por resolver. Preservar dados históricos e critérios validados.

## Referências e âmbito

1. Westgard QC. [Sigma-metrics of Lab Processes, 2012](https://www.westgard.com/lessons/basic-qc-practices/sigma-metrics-lab2012.html). Contagem de falhas e exemplos de indicadores de AEQ.
2. Westgard QC. [Six Sigma Table](https://www.westgard.com/resources/resources/sixsigtable.html). Correspondência entre defeitos por milhão e as duas escalas Sigma.
3. Westgard S. [Pop Quiz: what's the EQA failure rate of laboratories?](https://www.westgard.com/blog/pop-quiz-whats-the-eqa-failure-rate-of-laboratories.html), 2015. Exemplo de conversão de frequências em AEQ com uma população diferente da do CORE.
4. Kristensen GBB, Meijer P. [Interpretation of EQA results and EQA-based trouble shooting](https://pmc.ncbi.nlm.nih.gov/articles/PMC5382861/). *Biochem Med (Zagreb)*. 2017, 27(1), 49–62. DOI 10.11613/BM.2017.007. Investigação de resultados desviantes.
5. NIST/SEMATECH. [Confidence intervals for a binomial proportion, § 7.2.4.1](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm). Método de Wilson e alternativas.
6. Coelho J. *Seis Sigma nos laboratórios clínicos*, pp. 10–16 e 36–39. Documento do autor. Definição de oportunidades, transformação de DPMO, precisão da estimativa e discussão do deslocamento de 1,5 σ.

A especificação operacional para o CORE constitui uma proposta de implementação. A confirmação dos campos, regras de elegibilidade e classificações depende da verificação do projeto real.
