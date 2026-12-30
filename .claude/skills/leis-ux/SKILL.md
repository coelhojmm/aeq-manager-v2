---
name: leis-ux
description: 20 leis de UX para desenhar e rever ecrãs. Usa sempre que criares, mudares ou avaliares interface, navegação, formulários, onboarding ou paywall.
---

# Leis de UX

## Regras de uso

- Antes de desenhares um ecrã, escolhe as 2 ou 3 leis que mais importam para ele e diz ao utilizador quais são e porquê. Não tentes meter as 20 em todo o lado.
- Se duas leis chocarem, ganha a que ajudar a pessoa a acabar a tarefa com menos esforço.
- Ao rever um ecrã, para cada problema diz a lei, onde está e a correção concreta.
- Nunca uses estas leis para criar dark patterns: nada de urgência falsa, progresso falso ou opções pagas já selecionadas.
- Respeita o design system que o projeto já tem.

## As 20 leis

1. **Efeito estética-usabilidade**
   - Significa: as pessoas acham mais fácil de usar o que é bonito.
   - Aplica: cuida do aspeto, mas não o uses para esconder problemas de uso.
2. **Lei da proximidade**
   - Significa: o que está perto parece relacionado.
   - Aplica: deixa menos espaço dentro de um grupo e mais espaço entre grupos.
3. **Efeito Von Restorff**
   - Significa: o elemento diferente é o que se nota e se recorda.
   - Aplica: destaca uma só ação principal por ecrã.
4. **Efeito Zeigarnik**
   - Significa: lembramo-nos melhor do que ficou por acabar.
   - Aplica: mostra o progresso e deixa retomar a tarefa.
5. **Lei de Tesler**
   - Significa: há complexidade que não desaparece, só muda de lado.
   - Aplica: põe a app a tratar dela em vez do utilizador (valores automáticos, deteção, preenchimento).
6. **Lei de Prägnanz**
   - Significa: o cérebro lê as formas da maneira mais simples possível.
   - Aplica: usa formas e layouts simples e claros.
7. **Efeito de serial position**
   - Significa: lembramo-nos melhor do primeiro e do último item.
   - Aplica: põe aí o mais importante, em listas e menus.
8. **Progressive disclosure**
   - Significa: mostrar só o necessário agora.
   - Aplica: deixa o avançado a um toque de distância.
9. **Lei da região comum**
   - Significa: elementos dentro da mesma área parecem um grupo.
   - Aplica: usa cartões ou fundos só quando o espaço não chega.
10. **Goal gradient effect**
    - Significa: quanto mais perto do fim, mais motivação.
    - Aplica: mostra quanto falta, sem falsificar o progresso.
11. **Lei da semelhança**
    - Significa: o que parece igual parece fazer o mesmo.
    - Aplica: mesmo estilo para a mesma função, estilos diferentes para funções diferentes.
12. **Reconhecimento em vez de memória**
    - Significa: reconhecer uma opção à vista custa menos do que lembrar-se dela.
    - Aplica: mostra opções, recentes e exemplos em vez de obrigar a pessoa a lembrar-se.
13. **Princípio de Pareto**
    - Significa: poucas funcionalidades costumam concentrar a maior parte do uso.
    - Aplica: descobre quais são e dá-lhes prioridade.
14. **Navalha de Occam**
    - Significa: entre duas soluções que resolvem o mesmo, escolhe a mais simples.
    - Aplica: tira o que não faz falta.
15. **Lei de Parkinson**
    - Significa: uma tarefa estica até ocupar o tempo que lhe dás.
    - Aplica: encurta os fluxos e preenche o que já sabes.
16. **Conexão uniforme**
    - Significa: elementos ligados por uma linha, cor ou forma parecem mais relacionados.
    - Aplica: usa isto em passos e sequências.
17. **Paradoxo do utilizador ativo**
    - Significa: ninguém lê o manual, as pessoas começam logo a usar.
    - Aplica: ensina no momento, dentro da ação, em vez de com um tutorial longo.
18. **Carga cognitiva**
    - Significa: cada opção, texto e decisão gasta atenção.
    - Aplica: reduz escolhas e divide tarefas grandes.
19. **Efeito do padrão**
    - Significa: a maioria fica com a opção que já vem escolhida.
    - Aplica: escolhe a que é melhor para o utilizador, nunca a que o engana.
20. **Peak-end rule**
    - Significa: recordamos o melhor (ou pior) momento e o fim.
    - Aplica: cuida do momento principal e do ecrã final de cada fluxo.

## Verificações complementares

Não são leis: confirma-as em qualquer ecrã novo ou alterado. Num ecrã que já existe, assinala o que falha e propõe a correção; não refaças o que não foi pedido.

### Acessibilidade

- O texto acompanha o tamanho de letra do utilizador (`rem`/`em` em vez de `px` fixos) e o ecrã continua utilizável com zoom de 200 %.
- Respeita `prefers-reduced-motion` e `prefers-contrast`.
- A cor nunca é o único sinal: junta-lhe texto, forma ou posição (ex.: «Falha» escrito, não só vermelho). Contraste do texto normal de pelo menos 4,5:1.
- Tudo o que se faz com o rato faz-se com o teclado, com o foco visível.

### Tipografia

- Cria hierarquia com peso, tamanho e entrelinha em conjunto, não só com o tamanho.
- Entrelinha mais apertada em títulos e tabelas densas, mais folgada em texto corrido.
- Em colunas de números, algarismos de largura igual (`tabular-nums`) e alinhamento à direita.

### Feedback de estado e de erro

- Distingue quatro mensagens: estado (a carregar, a guardar), conclusão, aviso e erro. «Sem dados» não é o mesmo que «a carregar» nem que zero.
- Valida junto do campo, assim que a pessoa o acaba de preencher, e não só ao submeter.
- Um erro diz o que aconteceu e o que fazer a seguir, e não apaga o que a pessoa escreveu.
- Pede confirmação só em ações destrutivas ou irreversíveis.
