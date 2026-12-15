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
- CV% de todos os métodos > 10% (Plano 4.1 b): a escolha mantém-se mas fica assinalada — a
  confirmar se deve bloquear a avaliação estatística.
- Nenhum grupo com n ≥ 10 → só o BIAS (frente ao peer) pode decidir.
- A escolha automática poderá ser substituída manualmente, com registo de quem, quando e porquê.

## Interpretações do código que o plano não define (A CONFIRMAR)
1. **Grupo < 10 laboratórios ou n desconhecido** (alvo de consenso): o SDI não é usado.
   |BIAS| ≤ ETa → aceitável; |BIAS| > ETa → «requer avaliação técnica» (sem decisão automática).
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
- Secção 4.1 c): harmonização entre equipamentos (BIAS entre sistemas ≤ 2 SDpm, ≤ 2/3 ETa ou
  fracção do CVi). Requer resultados do mesmo analito em mais de um equipamento.
- Secção 4.2: critérios qualitativos (concordância com o peer group ou com ≥ 80% dos participantes).
- Secção 5: fluxo de análise de causa da falha (erro grosseiro → repetição da amostra →
  persiste/não persiste → investigação, acções correctivas, comparação com RCV%).
  É a base do módulo de investigação de falhas e da taxonomia (`aeq/domain/taxonomy.py`).
