"""Cabeçalhos de segurança do site público.

A CSP vale só para as páginas públicas: o admin do Wagtail usa scripts e
estilos inline e tem a sua própria proteção (login + CSRF). O site público
não executa JavaScript algum — JSON-LD (`application/ld+json`) é dado, não
script executado, então `script-src 'none'` não o bloqueia.
"""
from django.conf import settings
from django.http import HttpResponseNotFound, HttpResponsePermanentRedirect

CSP_PUBLICA = "; ".join([
    "default-src 'self'",
    "script-src 'none'",
    # Nada de terceiros (SPEC-0003 D5): as fontes são servidas pelo próprio
    # portal. A exceção ao Google Fonts de 02/11 acabou — ela mandava o IP de
    # cada visitante ao Google sem que ele soubesse.
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


class EntradaPublicaMiddleware:
    """O que chega pelo túnel da Cloudflare (ADR-0006 §4). A borda dela põe o
    Cf-Connecting-Ip em todo pedido e o visitante não consegue tirá-lo; quem
    entra por SSH e o changedetection, dentro do compose, não o têm.

    Pelo túnel, o painel e o webhook não existem, e http vira https. O
    SECURE_SSL_REDIRECT do Django não serve: redirecionaria também o painel
    por SSH (http://localhost) e o webhook (http://web:8000)."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.so_interno = ("/" + settings.LEXPUBLI_ADMIN_PATH, "/webhooks/")

    def __call__(self, request):
        if "Cf-Connecting-Ip" in request.headers:
            if (request.path_info.rstrip("/") + "/").startswith(self.so_interno):
                return HttpResponseNotFound()
            if settings.LEXPUBLI_HTTPS and not request.is_secure():
                return HttpResponsePermanentRedirect("https://" + request.get_host() + request.get_full_path())
        return self.get_response(request)


class CabecalhosSegurancaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.prefixos_isentos = ("/" + settings.LEXPUBLI_ADMIN_PATH, "/documents/")

    def __call__(self, request):
        resposta = self.get_response(request)
        if not request.path.startswith(self.prefixos_isentos):
            resposta.headers.setdefault("Content-Security-Policy", CSP_PUBLICA)
        resposta.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        resposta.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        return resposta
