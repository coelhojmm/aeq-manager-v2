# Pasta `dados/` (fica só no seu computador)

Tudo o que puser aqui é ignorado pelo Git e nunca vai para o GitHub.

- `aeq_dados.dump` — cópia inicial da base de dados (opcional). Se existir quando corre
  `./arrancar.sh` pela primeira vez, é carregada automaticamente.
- PDFs de relatórios AEQ a importar — ficam visíveis dentro da aplicação em `/dados`.
  Exemplo (num Terminal, na pasta do projecto):

      docker compose exec api python -m aeq.cli importar --actor "o seu nome" /dados/RELATORIO.pdf
      docker compose exec api python -m aeq.cli avaliar --actor "o seu nome"
