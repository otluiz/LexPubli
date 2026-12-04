"""SPEC-0002 D15: novidades para o RSS e os canais."""
import io
import urllib.error
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from concursos import novidades
from concursos.models import ConcursoPage, Novidade


@pytest.fixture
def mudou(exemplo):
    """Ponto de partida registrado e, depois dele, uma mudança no concurso."""
    c = exemplo["concurso"]
    assert novidades.registrar() == 1
    ConcursoPage.objects.filter(pk=c.pk).update(data_prova=timezone.localdate() + timedelta(days=40))
    return c


def test_primeira_rodada_nao_posta_e_mudanca_posta_uma_vez(mudou):
    posts = []
    assert novidades.postar(5, enviar=posts.append) == 0             # o que já estava no ar
    assert novidades.registrar() == 1 and novidades.registrar() == 0
    assert novidades.postar(5, enviar=posts.append) == 1 and novidades.postar(5, enviar=posts.append) == 0
    assert "Prova em" in posts[0] and "/sefaz-al-2026/" in posts[0]


def test_falha_do_telegram_nao_perde_o_post(mudou):
    novidades.registrar()

    def caiu(texto):
        raise novidades.ErroTelegram("429")
    with pytest.raises(novidades.ErroTelegram):
        novidades.postar(5, enviar=caiu)
    assert novidades.postar(5, enviar=lambda t: None) == 1


def test_velha_despublicada_ou_superada_nao_vai_ao_canal(mudou):
    novidades.registrar()
    ConcursoPage.objects.filter(pk=mudou.pk).update(data_prova=None)
    novidades.registrar()
    posts = []
    ConcursoPage.objects.filter(pk=mudou.pk).update(live=False)
    assert novidades.postar(5, enviar=posts.append) == 0
    ConcursoPage.objects.filter(pk=mudou.pk).update(live=True)
    assert novidades.postar(5, enviar=posts.append) == 1 and "Prova em" not in posts[0]     # só a última
    Novidade.objects.update(telegram_em=None, criada_em=timezone.now() - timedelta(days=4))
    assert novidades.postar(5, enviar=posts.append) == 0


def test_rss_lista_cada_mudanca_e_o_portal_aponta_para_ele(client, mudou):
    novidades.registrar()
    r = client.get("/novidades.xml")
    xml = r.content.decode()
    assert r["Content-Type"].startswith("application/rss+xml")
    assert xml.count("<item>") == 2 and xml.count('isPermaLink="false"') == 2 and "/sefaz-al-2026/" in xml
    assert 'type="application/rss+xml"' in client.get("/").content.decode()


def test_comando_so_posta_com_endereco_publico(mudou, settings, monkeypatch):
    posts = []
    monkeypatch.setattr("concursos.management.commands.publicar_novidades.postar", lambda n: posts.append(n) or 1)
    settings.LEXPUBLI_TELEGRAM_TOKEN, settings.LEXPUBLI_CANAL_TELEGRAM = "segredo", "https://t.me/lexpubli"
    call_command("publicar_novidades", "--simular")
    assert Novidade.objects.count() == 1 and not posts
    settings.WAGTAILADMIN_BASE_URL = "http://localhost:8190"
    call_command("publicar_novidades")
    assert Novidade.objects.count() == 2 and not posts
    settings.WAGTAILADMIN_BASE_URL = "https://lexpubli.com"
    call_command("publicar_novidades")
    assert posts == [5]


def test_envio_usa_o_canal_e_o_erro_nao_mostra_o_token(settings):
    settings.LEXPUBLI_TELEGRAM_TOKEN, settings.LEXPUBLI_CANAL_TELEGRAM = "segredo", "https://t.me/lexpubli/"
    pedidos = []

    def recusa(req, timeout):
        pedidos.append(req)
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"description":"bot is not a member"}'))
    with pytest.raises(novidades.ErroTelegram) as erro:
        novidades.enviar_telegram("oi", abrir=recusa)
    assert b'"@lexpubli"' in pedidos[0].data and "not a member" in str(erro.value) and "segredo" not in str(erro.value)


def test_painel_mostra_o_texto_do_whatsapp(admin_client, mudou):
    novidades.registrar()
    html = admin_client.get("/painel/").content.decode()
    assert "Texto pronto para o canal do WhatsApp" in html and "Prova em" in html
