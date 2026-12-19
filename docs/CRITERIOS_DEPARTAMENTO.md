# Critérios de decisão do departamento (AEQ, métodos quantitativos)

Fonte: Plano de Avaliação Externa da Qualidade do departamento (CRL), versão de 2017-04-17,
secções 3, 4 e 5. O documento original NÃO está no repositório (documento interno); aqui fica
apenas a regra implementada e onde está no código.

## Regra (secção 4.1)

| Tipo de alvo | Sigla na tabela de critérios | Falha quando | Código |
|---|---|---|---|
| Rastreável a sistema de referência | VARSR | \|BIAS%\| > ETa% (critério único) | `TargetTraceability.REFERENCE` |
| Não rastreável e/ou amostra não comutável (consenso do peer group ou de todos os participantes) | ANC e/ou VANRSR | \|BIAS%\| > ETa% **e** \|ID/SDI\| > 2,0 ou 3,0, com grupo de comparação ≥ 10 laboratórios (ideal ≥ 20) | `TargetTraceability.CONSENSUS` |

- Limite de SDI por programa: vem da tabela `config/criterios_desempenho_*.csv`.
- ETa% por análise: vem da versão escolhida de `config/eta/eta_limites_*.csv`.

## Grupo de comparação (decisão de 2026-12-15)
- Peer group com n ≥ 10 → frente ao peer group (valores publicados pela Labquality).
- Peer group com n < 10 → frente a todos os métodos, se esse grupo tiver n ≥ 10. BIAS% e SDI
  frente a todos são CALCULADOS pelo AEQ Manager (média e SD de «All methods»; SD censurado →
  sem SDI). Código: `aeq/domain/comparison.py`.
- CV% de todos os métodos > 10% (Plano 4.1 b): a escolha mantém-se e fica assinalada para
  revisão (decisão de José Coelho, 2026-12-15).
- Nenhum grupo com n ≥ 10 → só o BIAS (frente ao peer) pode decidir.
- A escolha automática poderá ser substituída manualmente, com registo de quem, quando e porquê.

## Interpretações do código que o plano não define (A CONFIRMAR)
1. **Grupo < 10 laboratórios ou n desconhecido** (alvo de consenso): o SDI não é usado.
   |BIAS| ≤ ETa → aceitável; |BIAS| > ETa → «requer avaliação técnica» (sem decisão automática).
   A decisão final é registada à parte pelo técnico (aceitável / falha / não avaliável, com
   justificação; migração 0014) — ver RELATORIOS.md, «Decisão final após avaliação técnica».
2. **Dados em falta**: só se conclui quando a conclusão não depende do dado em falta
   (lógica de três valores). Nunca se classifica por omissão.
3. **Labquality**: o valor-alvo é a média de consenso do grupo do método → ramo de consenso.

## Notas críticas para a próxima revisão do plano
- A nota de rodapé cita a EN/ISO 17511:2003; a edição em vigor é a ISO 17511:2020.
- «SDI > 3,0 (p < 0,01)»: para uma distribuição normal, |SDI| > 3 corresponde a p ≈ 0,003
  (bilateral) e |SDI| > 2 a p ≈ 0,046. A indicação está correcta como limite superior, mas pouco precisa.
- O consenso de todos os participantes exige CV% ≤ 10% (secção 4.1 b). O AEQ Manager ainda não
  verifica esta condição; a Labquality usa o grupo do método (peer group), onde ela não se aplica.

## Ainda não implementado (previsto)
- Secção 4.1 c): harmonização entre equipamentos — critério escolhido (< 2/3 ETa) já calculado
  na interface; falta gravar a avaliação e levá-la ao relatório (ver secção própria abaixo).
- Secção 4.2: critérios qualitativos (concordância com o peer group ou com ≥ 80% dos participantes).
- Secção 5: fluxo de análise de causa da falha (erro grosseiro → repetição da amostra →
  persiste/não persiste → investigação, acções correctivas, comparação com RCV%).
  É a base do módulo de investigação de falhas e da taxonomia (`aeq/domain/taxonomy.py`).

## Resultados censurados (16/12/2026, motor "criterio-departamento/2")

Um resultado "<a", "≤a", ">a" ou "≥a" não é um número. Nunca se usa o limite como valor nem o
D%/z que o organizador tenha calculado. A regra é avaliada nos extremos do intervalo de valores
compatíveis (concentração ≥ 0; ">a" sem limite superior): se a conclusão é a mesma em todo o
intervalo, é essa (ex.: "<0,5" com alvo 5,2 é falha em qualquer caso); se depende do valor real,
ou se o intervalo contém o alvo, o resultado é "não avaliável". Regista-se o BIAS/SDI do melhor
caso (o mais próximo do alvo), com o sinal.

## Metadados do valor-alvo (migração 0008)

Por resultado: método de atribuição (config/labquality_scheme_map.csv), incerteza
u(alvo) = fator × SEM publicado (L15: 1,25·SEM, Algoritmo A ISO 13528; L2: SEM — interpretação,
o relatório não a declara), rastreabilidade (consenso → não rastreável), comutabilidade
("desconhecida": o organizador não a declara) e se u < 0,3·σ (ISO 13528: incerteza do alvo
desprezável; caso contrário o z deve ser interpretado com cautela / z′). Dados 2025: 23 dos 73
resultados com SEM publicado têm u não desprezável.

## Versões da tabela de critérios

| Ficheiro | Alteração | Origem |
|---|---|---|
| `criterios_desempenho_2026-12-15.csv` | cópia literal da tabela do departamento | J. Coelho, 15/12/2026 |
| `criterios_desempenho_2026-12-17.csv` | L70 (LQ 2281, Interleucina-6) passa a activo (`Inativo=False`); nova linha L2.1 (LQ 2202, Lp(a)) com o critério do L2 | J. Coelho, 17/12/2026: «o L70 continua ativo»; «usa o mesmo critério no LQ2.1» |

Os serviços usam a versão mais recente; as anteriores ficam para reavaliação e auditoria.

## Analitos sem comparação com «todos os métodos» (motor v3, 17/12/2026)

A regra «peer group com n < 10 → avaliar frente a todos» pressupõe que os métodos medem o mesmo
(o Plano 4.1 b exige homogeneidade). Não é o caso da troponina I: os métodos de cTnI não estão
harmonizados e diferem sistematicamente entre si (ver Tate et al., Clin Chem Lab Med
2008;46:1489–1500, doi:10.1515/CCLM.2008.291). No L13 de 2025 a comparação com «todos»
produzia BIAS de +263% a +1369% (CV de todos 40–107%), ou seja, 10 «falhas» que refletem a
diferença entre fabricantes e não o desempenho do laboratório.

`config/comparacao/sem_comparacao_todos.csv` lista os analitos (código Edeia) que nunca se
comparam com «todos»; com peer < 10 decide só o BIAS publicado frente ao próprio método (n = 1 →
não avaliável; BIAS > ETa → avaliação técnica). Estado: **decidido por José Coelho em
17/12/2026** (cTnI, 2643; RDW-CV 102503 e RDW-SD 103503). Estas decisões ficam assinaladas:
flag «Só frente ao peer group…», sufixo «[só frente ao peer group]» na justificação e etiqueta
«só peer» na tabela de resultados. A versão do motor gravada em cada decisão inclui o SHA da
lista, por isso alterar a lista provoca reavaliação.

## Valor-alvo Labquality e tamanho do grupo

Os relatórios L13 e L15 declaram: Algoritmo A (ISO 13528) só com n ≥ 12 no grupo, u = 1,25·SEM;
com 2–11 resultados o alvo é a média após exclusão ±3SD da mediana, u = SEM; n = 1 sem alvo.
O importador aplica esta regra desde 17/12/2026. Resultados do L15 importados antes (cerca de
10 com n entre 2 e 11) mantêm a atribuição anterior (u sobrestimado em 25%); a decisão
(aceitável/falha) não depende deste metadado.

## Comparação entre equipamentos (secção 4.1c; decisão de 2026-12-18)

Quando a mesma amostra AEQ é medida em vários equipamentos (ex.: L77, analisadores CRL-511/512/513):

- **Critério (José Coelho, 18/12/2026):** a diferença entre equipamentos deve ser **< 2/3 do ETa%**.
- **Interpretação aplicada:** diferença = amplitude (máx − mín) em % da média dos equipamentos nessa
  amostra. Com 2 equipamentos é a própria diferença; com 3 ou mais é a maior diferença entre pares.
  Cumpre se amplitude% < 2/3 × ETa% (limite estrito). ETa = o mais exigente do analito.
- Independente do valor-alvo do organizador: avalia a harmonização interna, não a exactidão.
- Só valores numéricos sem operador (<, >); amostras com um só equipamento ficam de fora.
- **Estado:** calculado na vista Analito (frontend, `charts/instruments.ts`); ainda NÃO é gravado
  na base de dados nem entra no relatório mensal.
