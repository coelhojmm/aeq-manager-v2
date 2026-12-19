# Tratamento de falhas no contexto do analito (18/12/2026)

Desenho aprovado por José Coelho a 18/12/2026. A proposta está num Claude Doc do projecto.

## Ecrã da falha
O ecrã abre-se com o botão «Tratar falha», disponível em Visão geral, Resultados, Analito e
«Registos e acções». Também se abre clicando num caso ligado a resultados. O ecrã tem duas colunas.

- **Contexto (esquerda):**
  - cabeçalho do resultado (resultado, alvo do grupo usado, BIAS, ETa, SDI, n);
  - BIAS% do analito em todas as rondas, com uma série por equipamento e um anel no resultado em análise;
  - comparação entre equipamentos na ronda (< 2/3 ETa);
  - triângulo ETa;
  - histórico do analito;
  - outros analitos do mesmo envio e equipamento.
- **Caso (direita):**
  - hipóteses sugeridas;
  - classificação;
  - registo de evolução;
  - acções;
  - o que falta para fechar.

## Registo de evolução (migração 0013, `case_note`)
- As notas são datadas e só de acrescento: não se editam nem se apagam.
- Uma nota pode ter a data do facto (por exemplo, o dia do contacto com o fabricante).
- Não se acrescentam notas a um caso fechado.

## Hipóteses de causa (`services/hypotheses.py`, `GET /api/resultados/{id}/hipoteses`)
- As regras são determinísticas. Cada hipótese mostra a regra e os números que a sustentam.
- Nunca alteram a decisão nem o caso.
- «Usar como ponto de partida» copia o texto para a causa provável com a marca «[Hipótese sugerida
  pela app (regra N…), revista por <utilizador>]». Só fica gravado depois de «Guardar classificação».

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
