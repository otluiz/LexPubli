"""Captura de interesse por concurso (SPEC-0002): "avise-me quando mudar".

O pedido só entra na lista depois que a pessoa confirma pelo link recebido
(D7). A confirmação pede um clique em botão, porque antivírus de e-mail abre
os links sozinho. Nenhuma URL leva o e-mail: o gunicorn grava as URLs no log.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .eventos import _url_absoluta
from .models import ConcursoPage, Interesse, PedidoInteresse

log = logging.getLogger(__name__)
VALIDADE = timedelta(days=7)
POR_IP, POR_EMAIL = 10, 3                  # pedidos por hora


def _passou_do_limite(chave: str, limite: int) -> bool:
    # shortcut: o cache padrão é por processo (3 no gunicorn), então o teto real é até 3x; com
    # tráfego público, usar um cache compartilhado
    cache.add(chave, 0, 3600)
    return cache.incr(chave) > limite


def _ip(request) -> str:
    # atrás do proxy (LEXPUBLI_HTTPS), o último IP é o que o nosso proxy escreveu
    encaminhado = request.headers.get("X-Forwarded-For", "") if settings.LEXPUBLI_HTTPS else ""
    return encaminhado.split(",")[-1].strip() or request.META.get("REMOTE_ADDR", "")


def _link(nome: str, *args) -> str:
    return settings.WAGTAILADMIN_BASE_URL.rstrip("/") + reverse(nome, args=args)


def _exigir_ligada():
    if not settings.LEXPUBLI_CAPTURA_INTERESSE:
        raise Http404


def _pagina(request, titulo, texto, status=200, **extra):
    return render(request, "concursos/interesse.html", {"titulo": titulo, "texto": texto, **extra}, status=status)


@require_POST
def pedir(request, slug):
    _exigir_ligada()
    concurso = get_object_or_404(ConcursoPage.objects.live().public(), contest_slug=slug)
    enviado = redirect("interesse_enviado", slug=slug)
    if request.POST.get("site"):           # campo-armadilha: só robô preenche
        return enviado
    email = request.POST.get("email", "").strip().lower()
    try:
        validate_email(email)
        if len(email) > 254:
            raise ValidationError("longo")
    except ValidationError:
        return _pagina(request, "Confira o e-mail", "O endereço digitado não parece válido. Volte e tente de novo.",
                       status=400, concurso=concurso)
    if _passou_do_limite(f"interesse:ip:{_ip(request)}", POR_IP):
        return _pagina(request, "Muitos pedidos", "Recebemos muitos pedidos desta conexão. Tente de novo em uma hora.",
                       status=429, concurso=concurso)
    if _passou_do_limite(f"interesse:email:{email}", POR_EMAIL):
        return enviado                     # não enche a caixa de ninguém nem conta quem já pediu
    pedido = PedidoInteresse.objects.create(email=email, concurso=concurso, estudo="estudo" in request.POST,
                                            publicidade="publicidade" in request.POST)
    corpo = (f"Você pediu para ser avisado(a) quando houver novidade em:\n{concurso.title}\n\n"
             f"Confirme aqui (o link vale 7 dias):\n{_link('interesse_confirmar', pedido.token)}\n\n"
             "Se não foi você, ignore esta mensagem: sem a confirmação, nada é enviado.\n")
    try:
        EmailMessage("Confirme seu aviso no LexPubli", corpo, to=[email]).send()
    except OSError as exc:                 # inclui SMTPException
        log.error("confirmação de interesse não enviada: %s", type(exc).__name__)      # sem o e-mail no log
        pedido.delete()
        return _pagina(request, "Não conseguimos enviar", "O e-mail de confirmação não saiu. Tente de novo mais tarde.",
                       status=503, concurso=concurso)
    return enviado


@require_GET
def enviado(request, slug):
    _exigir_ligada()
    concurso = get_object_or_404(ConcursoPage.objects.live().public(), contest_slug=slug)
    return _pagina(request, "Falta um passo: confirme no seu e-mail",
                   "Enviamos um link de confirmação. Se não chegar em alguns minutos, olhe a caixa de spam.",
                   concurso=concurso, canais=True)


def confirmar(request, token):
    pedido = PedidoInteresse.objects.filter(token=token, criado_em__gte=timezone.now() - VALIDADE).first()
    if pedido is None:
        return _pagina(request, "Link vencido ou já usado",
                       "Se você ainda não confirmou, faça o pedido de novo na página do concurso.", status=404)
    if request.method != "POST":
        return _pagina(request, "Confirmar o aviso", "Quer receber um e-mail quando houver novidade neste concurso?",
                       concurso=pedido.concurso, confirmar=True, pedido=pedido)
    pedido.confirmar()
    return _pagina(request, "Pronto, aviso ativado",
                   "Você recebe um e-mail quando este concurso mudar. Cada e-mail traz o link para sair.",
                   concurso=pedido.concurso, canais=True)


@csrf_exempt                               # o botão "cancelar inscrição" do Gmail manda POST sem cookie (RFC 8058)
def sair(request, token, ofertas=False):
    interesse = get_object_or_404(Interesse, token=token)
    campo = "publicidade_descadastrada_em" if ofertas else "descadastrado_em"
    if getattr(interesse, campo) is None:
        setattr(interesse, campo, timezone.now())
        interesse.save(update_fields=[campo])
    return _pagina(request, "Você saiu da lista",
                   "Não enviaremos mais novidades e ofertas." if ofertas else
                   "Não enviaremos mais avisos deste concurso.", concurso=interesse.concurso)


# --- Disparo (D6): manage.py avisar_interessados ------------------------------
def _aviso(i: Interesse) -> EmailMessage:
    c, linhas = i.concurso, []
    linhas.append(f"Situação: {c.situacao}")
    if c.prazo_inscricoes:
        linhas.append(c.prazo_inscricoes.capitalize())
    if c.data_prova:
        linhas.append(f"Prova em {c.data_prova:%d/%m/%Y}")
    radar = c.radar()
    if radar:
        s = radar["av"].sinal
        linhas.append(f"Documento oficial: {s.get_tipo_display()[4:]}, {s.rotulo_data} {s.data_documento:%d/%m/%Y}")
    sair_url = _link("interesse_sair", i.token)
    pe = f"Para não receber mais avisos deste concurso:\n{sair_url}\n"
    if i.consente_publicidade_em and not i.publicidade_descadastrada_em:
        pe += f"Para sair só das novidades e ofertas:\n{_link('interesse_sair_ofertas', i.token)}\n"
    corpo = (f"Há novidade em: {c.title}\n\n" + "\n".join(linhas) +
             f"\n\nDetalhes e links oficiais:\n{_url_absoluta(c)}\n\n--\n{pe}")
    return EmailMessage(f"Novidade: {' '.join(c.title.split())}", corpo, to=[i.email], headers={
        "List-Unsubscribe": f"<{sair_url}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})


def avisar() -> dict:
    """Avisa quem confirmou e ainda não soube do estado atual do concurso. O
    estado avisado fica em cada interesse, gravado depois do envio: uma falha
    no meio não perde nem repete avisos (SPEC-0002 §7)."""
    r = {"enviados": 0, "falhas": 0}
    r["vencidos"] = PedidoInteresse.objects.filter(criado_em__lt=timezone.now() - VALIDADE).delete()[0]
    ativos = (Interesse.objects.filter(descadastrado_em=None, concurso__live=True)
              .select_related("concurso__orgao").prefetch_related("concurso__sinais"))
    for i in ativos:
        estado = i.concurso.estado_para_aviso
        if estado == i.estado_avisado:
            continue
        try:
            _aviso(i).send()
        except OSError as exc:
            log.error("aviso do interesse %s não enviado: %s", i.pk, type(exc).__name__)
            r["falhas"] += 1
            continue
        Interesse.objects.filter(pk=i.pk).update(estado_avisado=estado)
        r["enviados"] += 1
    return r
