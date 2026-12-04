"""Portal aberto pelo túnel da Cloudflare (ADR-0006 §4) e política de privacidade."""
from datetime import timedelta

import pytest
from django.utils import timezone

from concursos.interesse import limpar
from concursos.models import Interesse

TUNEL = {"HTTP_CF_CONNECTING_IP": "203.0.113.9"}


@pytest.mark.parametrize("caminho", ["/painel/", "/painel", "/painel/login/", "/webhooks/changedetection/"])
def test_painel_e_webhook_nao_existem_pelo_tunel(client, exemplo, caminho):
    assert client.get(caminho, **TUNEL).status_code == 404
    assert client.get(caminho).status_code != 404                # por SSH e dentro do compose, sim
    assert client.get("/", **TUNEL).status_code == 200


def test_http_vira_https_so_pelo_tunel(client, exemplo, settings):
    settings.LEXPUBLI_HTTPS = True
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    r = client.get("/?uf=AL", **TUNEL, HTTP_X_FORWARDED_PROTO="http")
    assert r.status_code == 301 and r["Location"] == "https://testserver/?uf=AL"
    assert client.get("/", **TUNEL, HTTP_X_FORWARDED_PROTO="https").status_code == 200
    assert client.get("/painel/login/").status_code == 200       # sem redirect no painel por SSH


def test_politica_de_privacidade(client, exemplo, settings):
    settings.LEXPUBLI_RESPONSAVEL, settings.LEXPUBLI_CAPTURA_INTERESSE = "Fulana de Tal", True
    html = client.get("/privacidade/").content.decode()
    assert "Fulana de Tal" in html and "mailto:contato@lexpubli.com" in html
    assert client.get("/sefaz-al-2026/").content.decode().count('href="/privacidade/"') == 2     # formulário e rodapé


def test_quem_saiu_de_tudo_e_apagado_em_30_dias(exemplo):
    velho, agora = timezone.now() - timedelta(days=31), timezone.now()

    def criar(email, **campos):
        Interesse.objects.create(email=email, concurso=exemplo["concurso"], confirmado_em=velho,
                                 estado_avisado=exemplo["concurso"].estado_para_aviso, **campos)
    criar("saiu@x.com", descadastrado_em=velho)
    criar("saiu-tudo@x.com", descadastrado_em=velho, consente_publicidade_em=velho, publicidade_descadastrada_em=velho)
    criar("quer-ofertas@x.com", descadastrado_em=velho, consente_publicidade_em=velho)
    criar("saiu-hoje@x.com", descadastrado_em=agora)
    criar("ativo@x.com")
    assert limpar()["apagados"] == 2
    assert set(Interesse.objects.values_list("email", flat=True)) == {"quer-ofertas@x.com", "saiu-hoje@x.com", "ativo@x.com"}
