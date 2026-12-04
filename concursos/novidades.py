"""Novidades do portal para os canais (SPEC-0002 D15).

Cada mudança de um concurso vira UMA Novidade, pela mesma regra do aviso por
e-mail (ConcursoPage.estado_para_aviso). Dela saem o RSS, o post no canal do
Telegram e o texto que o curador cola no canal do WhatsApp. O robô só publica:
não lê nem guarda nada de quem segue o canal.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.contrib.syndication.views import Feed
from django.utils import timezone

from .models import ConcursoPage, Novidade

FRESCA = timedelta(days=3)         # mais velha que isso não vai para canal: já não é novidade


class ErroTelegram(RuntimeError):
    pass


def registrar() -> int:
    """Grava a novidade de cada concurso que mudou. Devolve quantas. Na primeira
    vez, o que já está no ar é só o ponto de partida: entra no RSS, não no canal."""
    inicio = not Novidade.objects.exists()
    ultimo = dict(Novidade.objects.order_by("pk").values_list("concurso_id", "estado"))
    novas = []
    for c in ConcursoPage.objects.live().select_related("orgao").prefetch_related("sinais"):
        estado = c.estado_para_aviso
        if ultimo.get(c.pk) == estado:
            continue
        agora = timezone.now()
        novas.append(Novidade(concurso=c, estado=estado, titulo=" ".join(c.title.split()),
                              texto="\n".join(c.linhas_do_estado),
                              criada_em=(c.last_published_at or agora) if inicio else agora,
                              telegram_em=agora if inicio else None))
    return len(Novidade.objects.bulk_create(novas))


def frescas():
    """As recentes de concurso no ar, só a última de cada concurso, da mais antiga à mais nova."""
    recentes = (Novidade.objects.filter(concurso__live=True, criada_em__gte=timezone.now() - FRESCA)
                .select_related("concurso").order_by("criada_em", "pk"))
    return list({n.concurso_id: n for n in recentes}.values())


def enviar_telegram(texto: str, *, abrir=urllib.request.urlopen) -> None:
    canal = "@" + settings.LEXPUBLI_CANAL_TELEGRAM.rstrip("/").rsplit("/", 1)[-1]
    # o token vai na URL: nenhuma mensagem de erro pode levá-la
    req = urllib.request.Request(f"https://api.telegram.org/bot{settings.LEXPUBLI_TELEGRAM_TOKEN}/sendMessage",
                                 data=json.dumps({"chat_id": canal, "text": texto}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with abrir(req, timeout=20) as resp:
            resp.read()
    except urllib.error.HTTPError as exc:
        raise ErroTelegram(f"HTTP {exc.code} {exc.read().decode(errors='replace')[:200]}") from None
    except OSError as exc:
        raise ErroTelegram(type(exc).__name__) from None


def postar(limite: int, *, enviar=enviar_telegram) -> int:
    """Posta as pendentes no Telegram e grava logo após cada envio. ErroTelegram
    interrompe; as que faltaram saem na próxima rodada."""
    pendentes = [n for n in frescas() if n.telegram_em is None][:limite]
    for n in pendentes:
        enviar(n.mensagem)
        Novidade.objects.filter(pk=n.pk).update(telegram_em=timezone.now())
    return len(pendentes)


class NovidadesFeed(Feed):
    title = "LexPubli: novidades dos concursos"
    link = "/"
    description = "Concurso no radar, banca contratada, edital, inscrições e prova, com a fonte oficial."

    def items(self):
        return (Novidade.objects.filter(concurso__live=True).select_related("concurso")
                .order_by("-criada_em", "-pk")[:50])

    def item_title(self, n):
        return n.titulo

    def item_description(self, n):
        return n.texto

    def item_link(self, n):
        return n.url

    def item_guid(self, n):                # o link se repete a cada mudança do mesmo concurso
        return f"lexpubli-novidade-{n.pk}"

    item_guid_is_permalink = False

    def item_pubdate(self, n):
        return n.criada_em
