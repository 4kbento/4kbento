# Minerador de ofertas (MVP)

Varre a Biblioteca de Anuncios da Meta, agrupa por anunciante e mostra as ofertas
com mais anuncios ativos e mais tempo no ar.

## Instalar (no seu computador)

    cd minerador
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    playwright install chromium

## Rodar

    python main.py                  # varredura completa, imprime o top 10
    python main.py --palavra "typing course" --depurar   # teste pequeno + arquivos de diagnostico
    python main.py --arquivo tests/fixture_meta_sintetico.json --sem-paginas   # teste offline

O resultado tambem fica salvo em `resultados/`.

## O que cada oferta mostra

Numero de anuncios ativos, dias no ar (mais antigo e mediana), variacoes de criativo,
todas as paginas de vendas que o anunciante roda (com quantos anuncios em cada),
link da biblioteca filtrado no anunciante e um resumo de 3 linhas em portugues.

## Ajustar

Tudo em `config.yaml`: palavras-chave por nicho, pais (`ALL` = mundo), minimo de anuncios,
pesos da nota (quantidade e tempo no ar valem mais) e pausas do navegador.

## Limites conhecidos

- A API oficial da Meta nao traz anuncios comerciais fora da UE, por isso usamos o navegador.
- A Meta pode bloquear ou mudar a pagina. Se nada for lido, rode com `--depurar` e olhe `depuracao/`.
- IP de datacenter costuma ser bloqueado; no seu computador de casa deve funcionar melhor.
- O resumo e montado por regras, sem IA paga. O idioma e filtrado por heuristica de texto.

## Fonte pela API oficial (recomendada para Portugal)

Portugal esta na Uniao Europeia, entao a Ad Library API cobre os anuncios comerciais de la.
Nao sofre o bloqueio do navegador.

1. Entre em facebook.com/ads/library/api e confirme sua identidade (a Meta exige).
2. Em developers.facebook.com, crie um app e gere um token de acesso.
3. Copie `.env.example` para `.env` e preencha `META_ACCESS_TOKEN=`. Nunca envie o `.env` ao GitHub
   e nunca cole o token em conversas.
4. Rode: `MINERADOR_CONFIG=config_lowticket_pt.yaml python main.py` (a config ja usa `fonte: api`).
   Para voltar ao navegador, troque para `fonte: navegador`.

Limites da API: devolve o dominio do anuncio, nao o link completo da pagina de vendas
(quando falta, o destino sai como "a confirmar"); nao informa o total de anuncios, entao
contamos ate `api_paginas_max` paginas de 100; e tem limite de chamadas por hora.
