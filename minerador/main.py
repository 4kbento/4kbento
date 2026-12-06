"""Orquestra uma varredura manual: coleta, agrupa, pontua e imprime o top.

Uso:
  python main.py                    varredura completa (abre o navegador)
  python main.py --depurar          grava tela e respostas em ./depuracao
  python main.py --arquivo X.json   usa respostas ja salvas, sem acessar a Meta
"""
import argparse
import json
import os
import random
import time
from collections import Counter

import yaml

import analisador as an
import coletor as co
from coletor_api import ErroAPI


def carregar_config():
    with open(os.environ.get("MINERADOR_CONFIG", "config.yaml")) as f:
        return yaml.safe_load(f)


def descobrir(cfg, c, palavras):
    """Passo 1: busca cada palavra e conta quantos anuncios cada anunciante tem."""
    contagem, nomes, nicho_de = Counter(), {}, {}
    for nicho, lista in cfg["nichos"].items():
        for palavra in lista:
            if palavras and palavra not in palavras:
                continue
            print(f"  buscando '{palavra}' ({nicho})...", flush=True)
            achados = c.buscar(palavra)
            if not achados and cfg.get("repetir_se_vazio", True):
                print("    vazio, espero 90s e tento uma vez mais", flush=True)
                time.sleep(90)
                achados = c.buscar(palavra)
            print(f"    {len(achados)} anuncios", flush=True)
            time.sleep(cfg.get("pausa_entre_buscas", 0))
            for a in achados:
                if a["page_id"]:
                    contagem[a["page_id"]] += 1
                    nomes[a["page_id"]] = a["page_name"]
                    nicho_de.setdefault(a["page_id"], nicho)
    return contagem, nomes, nicho_de


def imprimir(ofertas, cfg):
    print("\n" + "=" * 70)
    print(f"TOP {len(ofertas)} OFERTAS")
    print("=" * 70)
    for i, o in enumerate(ofertas, 1):
        print(f"\n#{i}  {o['nome']}   (nota {o['nota']}/100)")
        print(f"Anuncios ativos: {o['ativos']}")
        print(f"Rodando ha: {o['idade_max_dias']} dias o mais antigo, "
              f"mediana {o['idade_mediana_dias']} dias | variacoes de criativo: {o['variacoes']}")
        print(f"Nicho: {o.get('nicho', '-')} | Primeiro anuncio visto (aprox.): {o['primeiro_anuncio']}")
        if o.get("destino"):
            print(f"Atencao: destino {o['destino']}")
        if o["paginas"]:
            print("Paginas de vendas:")
            for p in o["paginas"][:5]:
                print(f"  - {p['url']}  ({p['anuncios']} anuncios)")
        else:
            print("Paginas de vendas: nenhuma encontrada")
        print(f"Biblioteca de anuncios: {co.link_anunciante(o['page_id'], cfg.get('pais', 'ALL'))}")
        if o.get("resumo"):
            print("Resumo:\n  " + o["resumo"].replace("\n", "\n  "))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--depurar", action="store_true")
    ap.add_argument("--arquivo", help="JSON bruto da Meta, para testar sem acessar o site")
    ap.add_argument("--palavra", action="append", help="busca so esta palavra (pode repetir)")
    ap.add_argument("--sem-paginas", action="store_true", help="nao abre as paginas de vendas")
    args = ap.parse_args()
    cfg = carregar_config()
    ofertas = []

    if args.arquivo:
        # Modo teste: le anuncios de um arquivo e agrupa por anunciante
        with open(args.arquivo) as f:
            anuncios = co.extrair_anuncios(f.read())
        por_pagina = {}
        for a in anuncios:
            por_pagina.setdefault(a["page_id"], []).append(a)
        for pid, lista in por_pagina.items():
            lista = [a for a in lista if co.eh_idioma(a["texto"], cfg.get("idioma", "en")) is not False]
            if lista:
                ofertas.append(an.agrupar(lista))
    else:
        t0 = time.time()
        if cfg.get("fonte") == "api":
            from coletor_api import ColetorAPI
            coleta = ColetorAPI(cfg)
        else:
            coleta = co.Coletor(cfg, depurar=args.depurar)
        try:
          with coleta as c:
            print("Passo 1: descobrindo anunciantes...")
            contagem, nomes, nicho_de = descobrir(cfg, c, args.palavra)
            if not contagem:
                print("\nNenhum anuncio lido. Pelo navegador a Meta pode ter bloqueado; rode com --depurar.\n"
                      "Pela API, confira o token, o pais e as palavras-chave.")
                return
            candidatos = [p for p, _ in contagem.most_common(cfg["candidatos_por_varredura"])]
            print(f"\nPasso 2: aprofundando {len(candidatos)} anunciantes...")
            for pid in candidatos:
                print(f"  {nomes[pid]} ({pid})")
                anuncios, total = c.anunciante(pid)
                if anuncios:
                    o = an.agrupar(anuncios, total)
                    o["nicho"] = nicho_de[pid]
                    ofertas.append(o)
                time.sleep(random.uniform(cfg["navegador"]["pausa_min"], cfg["navegador"]["pausa_max"]))
        except ErroAPI as e:
            print(f"\nParei: {e}")
            return
        print(f"\nColeta levou {round(time.time() - t0)}s.")

    ofertas = [an.pontuar(o, cfg) for o in ofertas if o["ativos"] >= cfg["minimo_anuncios"]]
    ofertas.sort(key=lambda o: o["nota"], reverse=True)

    limite = cfg.get("preco_maximo_eur")
    if not args.sem_paginas:
        print("\nPasso 3: lendo paginas de vendas...")
        # com filtro de preco, le mais paginas que o top para ter de onde escolher
        for o in ofertas[: cfg["top"] * (3 if limite else 1)]:
            ficha = None
            for p in o["paginas"][:3]:      # tenta ate 3 paginas ate uma abrir
                ficha = an.ler_pagina_de_vendas(p["url"])
                if ficha.get("ok"):
                    break
                time.sleep(1)
            o["ficha"] = ficha
            o["resumo"] = an.resumo_pt(o, ficha)
            if ficha and not ficha.get("ok"):
                o["destino"] = "a confirmar (a pagina nao abriu)"
        if limite:
            lidas = [o for o in ofertas if "ficha" in o]
            def baixo(o):
                p = (o.get("ficha") or {}).get("preco_eur_min")
                return p is not None and p <= limite
            confirmados = [o for o in lidas if baixo(o)]
            # sem preco confirmado: fica separado, nao entra como low ticket
            o_incertos = [o for o in lidas if not baixo(o) and (o.get("ficha") or {}).get("preco_eur_min") is None]
            for o in o_incertos:
                o["destino"] = o.get("destino", "preco nao confirmado na pagina")
            ofertas = confirmados[: cfg["top"]] + o_incertos[:5]
            print(f"  {len(confirmados)} com preco ate {limite} EUR; {len(o_incertos)} sem preco confirmado")
    ofertas = ofertas[: cfg["top"] + (5 if limite else 0)]

    imprimir(ofertas, cfg)
    os.makedirs("resultados", exist_ok=True)
    saida = time.strftime("resultados/ofertas_%Y%m%d_%H%M.json")
    with open(saida, "w") as f:
        json.dump(ofertas, f, indent=1, ensure_ascii=False)
    print(f"\nSalvo em {saida}")


if __name__ == "__main__":
    main()
