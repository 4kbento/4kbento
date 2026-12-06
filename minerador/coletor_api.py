"""Coletor pela API oficial da Meta (Ad Library API, endpoint ads_archive).

Cobre anuncios comerciais da Uniao Europeia (Portugal incluido) e anuncios
politicos. Nao sofre o bloqueio do navegador. Precisa de um token no .env:

    META_ACCESS_TOKEN=...

Limite conhecido: a API nao devolve o link completo da pagina de vendas, so o
dominio mostrado no anuncio (ad_creative_link_captions). Quando o dominio nao
vem, o destino fica "a confirmar". Nao adivinhamos URL.
"""
import os
import random
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

VERSAO = "v21.0"
URL = f"https://graph.facebook.com/{VERSAO}/ads_archive"
CAMPOS = ",".join([
    "id", "page_id", "page_name", "ad_delivery_start_time", "ad_delivery_stop_time",
    "ad_creative_bodies", "ad_creative_link_titles", "ad_creative_link_captions",
    "ad_creative_link_descriptions", "ad_snapshot_url", "languages", "publisher_platforms",
])
# Codigos de erro da Meta que significam "pare e espere"
ERROS_LIMITE = {4, 17, 32, 613}


class ErroAPI(Exception):
    pass


def _data_para_ts(texto):
    """'2026-11-02' (ou ISO) para timestamp unix, em UTC."""
    try:
        return int(datetime.strptime(texto[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    except (ValueError, TypeError):
        return None


def _dominio_valido(caption):
    c = (caption or "").strip().lower()
    return bool(c) and "." in c and " " not in c and len(c) < 100


def normalizar(a):
    """Anuncio da API para o mesmo dict simples usado pelo resto do projeto."""
    corpos = a.get("ad_creative_bodies") or []
    titulos = a.get("ad_creative_link_titles") or []
    caps = a.get("ad_creative_link_captions") or []
    links = ["https://" + c.strip().lower() for c in caps if _dominio_valido(c)]
    return {
        "id": str(a["id"]),
        "page_id": str(a.get("page_id") or ""),
        "page_name": a.get("page_name") or "",
        "inicio": _data_para_ts(a.get("ad_delivery_start_time")),
        "fim": _data_para_ts(a.get("ad_delivery_stop_time")),
        "ativo": not a.get("ad_delivery_stop_time"),
        "links": links,
        "texto": " ".join(corpos[:1] + titulos[:1]).strip(),
        "formato": None,
        "cta": None,
        "snapshot": a.get("ad_snapshot_url"),
    }


class ColetorAPI:
    def __init__(self, cfg, depurar=False):
        load_dotenv()
        self.cfg = cfg
        self.token = os.getenv("META_ACCESS_TOKEN", "").strip()
        self.sessao = requests.Session()
        self.paginas_max = cfg.get("api_paginas_max", 5)   # 5 paginas x 100 = 500 anuncios
        self.pausa = cfg.get("api_pausa", 1.5)

    def __enter__(self):
        if not self.token:
            raise ErroAPI("Falta META_ACCESS_TOKEN no arquivo .env (veja o README).")
        return self

    def __exit__(self, *a):
        self.sessao.close()

    # ------------------------------------------------------------ nucleo

    def _pedir(self, params):
        """Uma chamada, com tratamento dos erros que importam."""
        params = dict(params, access_token=self.token)
        r = self.sessao.get(URL, params=params, timeout=30)
        try:
            corpo = r.json()
        except ValueError:
            raise ErroAPI(f"Resposta inesperada da Meta (HTTP {r.status_code}).")
        erro = corpo.get("error")
        if erro:
            codigo = erro.get("code")
            if codigo in ERROS_LIMITE:
                raise ErroAPI("Limite de chamadas da Meta atingido. Espere uma hora e rode de novo. "
                              f"({erro.get('message', '')[:120]})")
            if codigo in (190, 102):
                raise ErroAPI("Token invalido ou expirado. Gere outro e atualize o .env.")
            if codigo == 10 or erro.get("error_subcode") == 2332002:
                raise ErroAPI("A conta precisa aceitar os termos e confirmar identidade em "
                              "facebook.com/ads/library/api antes de usar a API.")
            raise ErroAPI(f"Erro da Meta: {erro.get('message', '')[:200]}")
        return corpo

    def _listar(self, extra):
        """Percorre as paginas de resultado e devolve os anuncios normalizados."""
        pais = self.cfg.get("pais", "PT")
        params = {
            "ad_reached_countries": f'["{pais}"]',
            "ad_active_status": "ACTIVE",
            "ad_type": "ALL",
            "fields": CAMPOS,
            "limit": 100,
        }
        if self.cfg.get("idioma"):
            params["languages"] = f'["{self.cfg["idioma"]}"]'
        params.update(extra)
        achados, proxima, n = {}, None, 0
        while n < self.paginas_max:
            corpo = self._pedir(params) if proxima is None else self._seguir(proxima)
            for a in corpo.get("data", []):
                achados[str(a["id"])] = normalizar(a)
            proxima = (corpo.get("paging") or {}).get("next")
            n += 1
            if not proxima:
                break
            time.sleep(self.pausa + random.random())
        return list(achados.values()), (proxima is None)

    def _seguir(self, url):
        r = self.sessao.get(url, timeout=30)
        corpo = r.json()
        if corpo.get("error"):
            raise ErroAPI(f"Erro da Meta: {corpo['error'].get('message', '')[:200]}")
        return corpo

    # --------------------------------------------- mesma interface do navegador

    def buscar(self, palavra):
        """Anuncios ativos que contem a palavra, ja filtrados por idioma e PT-PT."""
        from coletor import eh_idioma, eh_pt_pt
        anuncios, _ = self._listar({"search_terms": palavra})
        idioma = self.cfg.get("idioma", "en")
        ok = [a for a in anuncios if a["texto"] and eh_idioma(a["texto"], idioma) is not False]
        if self.cfg.get("so_pt_pt"):
            ok = [a for a in ok if eh_pt_pt(a["texto"])]
        time.sleep(self.pausa)
        return ok

    def anunciante(self, page_id):
        """Todos os anuncios ativos de um anunciante. O total so e exato se
        todas as paginas foram lidas; senao devolvemos None e o analisador
        usa a contagem lida."""
        anuncios, completo = self._listar({"search_page_ids": f"[{page_id}]"})
        time.sleep(self.pausa)
        return anuncios, (len(anuncios) if completo else None)
