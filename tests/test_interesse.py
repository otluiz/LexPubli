"""SPEC-0002: captura de interesse por concurso."""
import re
from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import caches
from django.core.cache.backends.db import DatabaseCache
from django.core.management import call_command
from django.utils import timezone

from concursos.interesse import avisar
from concursos.models import ConcursoPage, Interesse, PedidoInteresse

PEDIR = "/interesse/sefaz_al_2026/"


@pytest.fixture
def ligada(settings, exemplo):
    settings.LEXPUBLI_CAPTURA_INTERESSE = True
    caches["limites"].clear()
    return exemplo["concurso"]


def _confirmar(client, **dados):
    client.post(PEDIR, {"email": "Ana@X.com", **dados})
    caminho = re.search(r"/interesse/confirmar/[0-9a-f-]+/", mail.outbox[-1].body).group()
    assert client.get(caminho).status_code == 200
    return caminho, client.post(caminho)


def test_desligada_nao_deixa_vestigio(client, exemplo):
    html = client.get("/sefaz-al-2026/").content.decode()
    assert "captura" not in html and "/interesse/" not in html
    assert client.post(PEDIR, {"email": "a@x.com"}).status_code == 404


def test_canal_aparece_sem_a_captura_e_so_com_endereco(client, exemplo, settings):
    settings.LEXPUBLI_CANAIS = [("Canal no Telegram", "https://t.me/lexpubli")]
    html = client.get("/sefaz-al-2026/").content.decode()
    assert 'href="https://t.me/lexpubli"' in html and 'type="email"' not in html and "WhatsApp" not in html


def test_pedido_so_entra_na_lista_depois_de_confirmar(client, ligada, settings):
    settings.LEXPUBLI_CANAIS = [("Canal no WhatsApp", "https://whatsapp.com/channel/x")]
    assert 'name="email"' in client.get("/sefaz-al-2026/").content.decode()
    r = client.post(PEDIR, {"email": "Ana@X.com"}, follow=True)
    assert "confirme no seu e-mail" in r.content.decode() and "whatsapp.com/channel/x" in r.content.decode()
    assert mail.outbox[0].to == ["ana@x.com"] and "ana@x.com" not in mail.outbox[0].body
    caminho = re.search(r"/interesse/confirmar/[0-9a-f-]+/", mail.outbox[0].body).group()
    client.get(caminho)                                          # antivírus abrindo o link não confirma
    assert not Interesse.objects.exists()
    client.post(caminho)
    i = Interesse.objects.get()
    assert i.email == "ana@x.com" and i.confirmado_em and i.intencao == "aviso" and not i.consente_publicidade_em
    assert not PedidoInteresse.objects.exists() and client.post(caminho).status_code == 404


def test_cada_caixa_tem_o_seu_consentimento_e_reinscricao_nao_duplica(client, ligada):
    _confirmar(client)
    _confirmar(client, estudo="on", publicidade="on")
    i = Interesse.objects.get()
    assert i.intencao == "aviso_e_estudo" and i.consente_publicidade_em
    client.get(f"/interesse/sair/{i.token}/ofertas/")
    i.refresh_from_db()
    assert i.publicidade_descadastrada_em and not i.descadastrado_em


def test_robo_email_invalido_e_excesso(client, ligada):
    assert client.post(PEDIR, {"email": "a@x.com", "site": "http://spam"}).status_code == 302
    assert client.post(PEDIR, {"email": "isto não é e-mail"}).status_code == 400
    assert not mail.outbox and not PedidoInteresse.objects.exists()
    for _ in range(5):
        client.post(PEDIR, {"email": "vitima@x.com"})
    assert len(mail.outbox) == 3                                 # não enche a caixa de ninguém
    assert [client.post(PEDIR, {"email": f"a{n}@x.com"}).status_code for n in range(6)][-1] == 429


def test_limite_e_um_so_para_todos_os_workers(client, ligada):
    # outro worker do gunicorn = outra conexão ao cache, sem a memória deste processo
    outro_worker = caches.create_connection("limites")
    assert isinstance(outro_worker, DatabaseCache)              # o locmem se divide por processo
    for _ in range(3):
        client.post(PEDIR, {"email": "vitima@x.com"})
    assert outro_worker.get("interesse:email:vitima@x.com") == 3
    assert outro_worker.get("interesse:ip:127.0.0.1") == 3


def test_falha_no_envio_nao_promete(client, ligada, monkeypatch):
    def falha(self):
        raise ConnectionRefusedError
    monkeypatch.setattr("concursos.interesse.EmailMessage.send", falha)
    assert client.post(PEDIR, {"email": "a@x.com"}).status_code == 503
    assert not PedidoInteresse.objects.exists()


def test_aviso_so_quando_muda_so_a_quem_acompanha_e_uma_vez(client, ligada, monkeypatch):
    _confirmar(client)
    mail.outbox.clear()
    assert avisar()["enviados"] == 0                             # nada mudou desde a inscrição
    ConcursoPage.objects.filter(pk=ligada.pk).update(data_prova=timezone.localdate() + timedelta(days=40))
    with monkeypatch.context() as m:
        m.setattr("concursos.interesse.EmailMessage.send", lambda self: (_ for _ in ()).throw(TimeoutError()))
        assert avisar() == {"enviados": 0, "falhas": 1}
    assert avisar()["enviados"] == 1 and avisar()["enviados"] == 0       # a falha não perdeu nem repetiu
    aviso, i = mail.outbox[0], Interesse.objects.get()
    assert aviso.to == ["ana@x.com"] and "Prova em" in aviso.body and "/sefaz-al-2026/" in aviso.body
    assert str(i.token) in aviso.extra_headers["List-Unsubscribe"]
    assert client.post(f"/interesse/sair/{i.token}/").status_code == 200
    ConcursoPage.objects.filter(pk=ligada.pk).update(data_prova=None)
    assert avisar()["enviados"] == 0


def test_pedido_vencido_e_apagado(client, ligada, settings):
    client.post(PEDIR, {"email": "a@x.com"})
    PedidoInteresse.objects.update(criado_em=timezone.now() - timedelta(days=8))
    p = PedidoInteresse.objects.get()
    assert client.post(f"/interesse/confirmar/{p.token}/").status_code == 404
    settings.LEXPUBLI_CAPTURA_INTERESSE = False                  # a limpeza não depende da captura ligada
    call_command("avisar_interessados")
    assert not PedidoInteresse.objects.exists()


def test_formulario_exige_csrf(ligada):
    from django.test import Client

    assert Client(enforce_csrf_checks=True).post(PEDIR, {"email": "a@x.com"}).status_code == 403
