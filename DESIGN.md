# Design — painel do vagas

Direção escolhida em 3/12: **padrão limpo** (referência de acabamento: Linear, Vercel). Implementada como a última
camada de CSS em `src/vagas/dashboard_static/index.html` (bloco `Tema "padrão limpo"`). Para mudar o visual, troque a
camada; não mexa nas regras de estrutura nem em ids/classes/`data-*` (os testes dependem deles).

## Regras

- **Cor só para status.** Verde = enviada/ok, âmbar = pede atenção, vermelho = falhou, azul = ação/seleção/foco.
  Superfícies, texto e gráficos neutros (zinco). Nada de cor por assunto, gradiente, brilho ou vidro (blur).
- **Uma fonte:** a do sistema (`Segoe UI Variable` no Windows, San Francisco no iPhone, Roboto no Android). Sem CDN.
  Números tabulares em todo o painel.
- **Escala:** títulos 18/14 px peso 600, texto 14, apoio 12–13; números de destaque 40 (status) e 28 (cartões).
- **Espaço:** múltiplos de 4 (8, 12, 16, 20, 28). Raio 10 (cartões), 6–8 (botões, campos).
- **Movimento:** 150–250 ms, só em mudança de estado (hover, barra de progresso) e um esmaecer de 180 ms ao trocar
  de tela. A atualização de 30 s não anima nem reconta números. `prefers-reduced-motion` desliga tudo.
- **Botão principal** = tinta (preto no claro, branco no escuro); perigo = contorno vermelho.
- Foco visível (contorno azul 2 px), seleção e barra de rolagem com as cores do tema; claro e escuro.

## Visão do dia (ordem)

1. **Status** (`.status`): enviando/dormindo/parado, enviadas hoje × teto com barra, fila, encontradas, total, IA no
   mês; fonte em pausa aparece como aviso âmbar com link para Contas e logins.
2. **O que pede a pessoa** (`.kpis`, 4 cartões iguais): Precisam de você, Retornos, Próxima entrevista, Falhas hoje.
   A borda só ganha cor quando há algo.
3. Consulta: funil de hoje, ritmo do dia, últimas enviadas, 14 dias, descartes, stacks, resultado por canal.

## Celular (< 820 px)

Barra de abas fixa (sem blur), status em duas colunas, cartões 2×2, tabelas viram cartões.
