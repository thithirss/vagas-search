# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Uma pessoa só: o dono do bot, desenvolvedor procurando emprego. Abre o painel tanto no PC (às vezes no trabalho, de relance entre tarefas) quanto no celular (pelo link do Telegram, via túnel). Por igual nos dois.

## Product Purpose

Painel de controle de um robô pessoal de candidaturas a vagas de desenvolvimento (LinkedIn, Indeed, Gupy, InHire e sites de empresas). O robô busca, classifica, monta o currículo e se candidata sozinho; o painel serve para a pessoa saber, em segundos:

1. se o robô está enviando (enviadas hoje, rodando, parado ou travado, fonte em pausa);
2. o que precisa dela (perguntas de formulário, logins, contas em portais);
3. o que as empresas responderam (retornos, próximas etapas, entrevistas);
4. o que falhou e por quê.

Sucesso: mais entrevistas, com o mínimo de tempo dela no painel.

## Positioning

Não é um ATS nem um job board: é a cabine de um robô que trabalha por uma pessoa. O painel mostra o trabalho feito por ela e só pede atenção quando algo realmente depende dela.

## Operating Context

- Servido localmente por `vagas dashboard --serve` (http://localhost:8765) e no celular por túnel com chave.
- Página única `src/vagas/dashboard_static/index.html` (HTML + CSS + JS sem framework), dados por `/api/*` em `src/vagas/dashboard.py`.
- Telas: Visão do dia, Precisa de você, Retornos, Entrevistas, LinkedIn, Contas e logins, Enviadas, Fila, Falhas e tentativas, Descartadas hoje, Cursos por stack, Banco de respostas, Execução, Preferências.
- Atualiza a cada ~30 s; leva do dia pode rodar por 15 h.

## Capabilities and Constraints

- Sem build: tudo num arquivo; nenhum CDN obrigatório (deve abrir offline no PC).
- No celular (< 820 px) há barra de abas fixa e tabelas viram cartões.
- `prefers-reduced-motion` respeitado.
- Testes de navegador (`tests/test_intelligence_dashboard.py`) dependem de ids, classes e `data-*` atuais: a estrutura e o JS ficam; o visual muda.
- Idioma pt-BR.

## Brand Commitments

Nenhum nome, logo ou cor obrigatórios. Queixas da pessoa (3/12): "bagunçado" (informação demais, difícil achar) e "visual amador" (cores, fontes e efeitos com cara de improviso).

Direção escolhida pela pessoa (3/12): **padrão limpo** (canon da categoria, acabamento de Linear/Vercel): neutro, uma fonte, espaçamento rígido, cor só para status. Detalhes em `DESIGN.md`.

## Evidence on Hand

Dados reais do SQLite local (vagas, candidaturas, retornos, entrevistas). Nada de números inventados no painel.

## Product Principles

1. Status primeiro: em um olhar, "está enviando?" e "precisa de mim?".
2. Pedir atenção só quando depende da pessoa; o resto é consulta.
3. Uma ação por cartão, agrupada (uma pendência repetida em 19 vagas é um cartão).
4. Igualmente bom no PC e no celular.
