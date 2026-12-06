"""Teste do coletor da API com respostas SIMULADAS (sem token, sem rede)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import coletor_api as ca

resp1 = {"data": [
  {"id": "1", "page_id": "10", "page_name": "Guia Fit PT", "ad_delivery_start_time": "2026-10-01",
   "ad_creative_bodies": ["Descobre o guia completo para treinar em casa e comer melhor. Acesso imediato por apenas 9,90 euros."],
   "ad_creative_link_titles": ["Guia Fit"], "ad_creative_link_captions": ["guiafit.example"]},
  {"id": "2", "page_id": "10", "page_name": "Guia Fit PT", "ad_delivery_start_time": "2026-11-20",
   "ad_creative_bodies": ["Treina em casa com um plano simples e sem equipamento, feito para quem tem pouco tempo."],
   "ad_creative_link_captions": ["Saiba mais"]}],
  "paging": {"next": "https://graph.facebook.com/next"}}
resp2 = {"data": [{"id": "3", "page_id": "10", "page_name": "Guia Fit PT", "ad_delivery_start_time": "2026-09-15",
   "ad_creative_bodies": ["Muitas pessoas na tua idade perdem massa muscular, mas isto pode ser revertido com este plano."],
   "ad_creative_link_captions": ["guiafit.example"]}]}

class R:
    def __init__(s, d): s.d, s.status_code = d, 200
    def json(s): return s.d
chamadas = []
def fake_get(self, url, params=None, timeout=0):
    chamadas.append((url, params)); return R(resp1 if "next" not in url else resp2)

import requests
requests.Session.get = fake_get
os.environ["META_ACCESS_TOKEN"] = "TOKEN_FALSO"
cfg = {"pais": "PT", "idioma": "pt", "so_pt_pt": True, "api_pausa": 0}
with ca.ColetorAPI(cfg) as c:
    anuncios, total = c.anunciante("10")
    assert len(anuncios) == 3 and total == 3, (len(anuncios), total)
    assert anuncios[0]["links"] == ["https://guiafit.example"], anuncios[0]["links"]
    assert anuncios[1]["links"] == [], "caption que nao e dominio nao vira link"
    assert anuncios[0]["inicio"] and anuncios[0]["ativo"] is True
    p = chamadas[0][1]
    assert p["ad_active_status"] == "ACTIVE" and p["ad_reached_countries"] == '["PT"]'
    assert p["search_page_ids"] == "[10]" and "TOKEN" in p["access_token"]
    import analisador as an
    o = an.agrupar(anuncios, total)
    assert o["ativos"] == 3 and o["paginas"][0]["url"] == "https://guiafit.example"
print("teste da API simulada: ok")
