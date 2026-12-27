# Tratamento de falhas e comentários

Desenho inicial aprovado por José Coelho a 18/12/2026; revisto a 27/12/2026, a pedido dele, por estar
completo mas pouco prático: os dados apareciam em vários sítios, uma falha comentada ou fechada
continuava assinalada como no primeiro dia e só se comentava bem a partir da falha.

## Decisão e estado do tratamento são coisas diferentes
A decisão do critério («Falha») é um facto e não muda. O **estado do tratamento** diz o que falta e é
calculado num só sítio (`domain/treatment.py`), igual em todos os ecrãs:

| Estado | Quando |
| --- | --- |
| Por tratar | falha sem caso; avaliação técnica sem decisão final |
| Em tratamento | caso aberto |
| Aguarda próxima ronda | caso aberto, à espera de confirmação (`verificacao_eficacia` na base) |
| Tratada | caso fechado; avaliação técnica com decisão final que não é falha |

Um comentário, só por si, não dá uma falha por tratada: falta a causa. Em «Visão geral», «A precisar
de atenção» mostra só o que não está tratado. As contagens dos relatórios, do Pareto e do sigma não mudam.

## Menu «Tratamento» (antes «Registos e acções»)
Uma lista para todos os programas, separada por estado, com pesquisa. Os resultados do mesmo caso
ocupam uma linha. «Só comentados» junta os comentários em resultados sem nada a tratar. As ocorrências
do ensaio e as falhas administrativas sem resultado têm separador próprio.

## Página do resultado
Abre-se com «Tratar», «Continuar», «Ver» ou, nos aceitáveis, «Comentar».

- **Esquerda:** BIAS% em todas as rondas; outras falhas e comentários do analito em todos os
  programas, primeiro os que estão em aberto; resultados do analito; mesmo envio; e, em «Mais
  contexto», comparação entre equipamentos e triângulo ETa.
- **Direita:** tratamento (causa, acções, conclusão) e cronologia. O caso cria-se ao guardar pela
  primeira vez. Falhas do mesmo analito e ronda podem ser tratadas em conjunto.

**Regras de fecho** (inalteradas): categoria; causa, salvo «indeterminada»; se analítica, impacto nos
doentes e uma acção correctiva concluída.

**Aguardar próxima ronda** exige categoria e causa. Já não exige uma acção concluída, porque há falhas
que só a ronda seguinte esclarece. A app mostra os resultados do mesmo analito e programa nas rondas
posteriores. Não sabe se as amostras foram processadas depois da acção: isso confirma-o quem conclui.

## Comentários e cronologia (migração 0016)
- Qualquer resultado pode ser comentado, em qualquer altura, mesmo com o caso fechado.
- Editar cria uma versão nova. Ficam visíveis o autor original, quem editou, quando, e as versões anteriores.
- Pode indicar-se a data do facto, se for diferente da do registo; é por ela que a cronologia ordena.
- A cronologia junta comentários, notas do caso, decisões finais e alterações do caso (de `audit_log`).
- As notas de caso (`case_note`) servem os casos sem resultado; editam-se enquanto o caso está aberto.
- API: `GET /api/tratamento` (`?analito=` para um só analito) e `cronologia` no resultado e no caso.

## Hipóteses de causa (`services/hypotheses.py`, `GET /api/resultados/{id}/hipoteses`)
- As regras são determinísticas. Cada hipótese mostra a regra e os números que a sustentam.
- Nunca alteram a decisão nem o caso.
- «Usar como ponto de partida» copia o texto para a causa provável com a marca «[Hipótese sugerida
  pela app (regra N…), revista por <utilizador>]». Só fica gravado depois de guardar o tratamento.

| # | Padrão | Hipótese |
| --- | --- | --- |
| 1 | resultado ≈ 10^k × alvo (±10 %) | unidades/transcrição (administrativa) |
| 2 | cumpre (ETa/2) o alvo de outra amostra da ronda | troca de amostras (administrativa) |
| 3 | frente a «todos», n < 10, aviso de CV% | limitação da avaliação |
| 4 | ≥ 4 resultados seguidos (mesmo equipamento) com o mesmo sinal | erro sistemático |
| 5 | BIAS médio por ronda monótono em 4 rondas, variação ≥ ETa/2 | deriva |
| 6 | 2 amostras (alvos ≥ 1,5×): BIAS% ou diferença absoluta semelhantes (≤ 30 %) | erro proporcional / constante |
| 7 | só este equipamento > ETa, os outros ≤ ETa | equipamento específico |
| 8 | todos os equipamentos com o mesmo sinal e > ETa/2 | causa comum (reagente, calibrador, comutabilidade) |
| 9 | ≥ 3 resultados anteriores e restantes amostras aceitáveis, sem 4/5 | falha isolada (aleatório/pré-analítico) |
| 10 | só a amostra de menor (ou maior) concentração em falha | nível baixo (LoQ) / alto (linearidade) |
| 11 | outros analitos em falha no mesmo envio (e equipamento) | causa comum ao envio |

Os limiares são propostas, a validar pelo responsável. Estão definidos em constantes no topo do
módulo. As regras não usam dados de CIQ, de lotes nem de calibrações, porque a app ainda não os tem.

## Decisão final após avaliação técnica
Num resultado «requer avaliação técnica», o ecrã da falha mostra o cartão «Decisão final após
avaliação técnica»: o técnico escolhe aceitável, falha ou não avaliável e escreve a
justificação. Fica registado quem e quando; pode ser substituída por nova decisão (o histórico
mantém-se). Um caso fechado com causa externa (ex.: «N muito baixo») não decide o resultado:
é a decisão final que o tira de pendente. Regras de contagem em RELATORIOS.md.
