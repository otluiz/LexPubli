"""Variáveis de todas as páginas do portal."""
from django.conf import settings


def ecossistema(request):
    return {"LEXLEARN_URL": settings.LEXPUBLI_LEXLEARN_URL,
            "CAPTURA_INTERESSE": settings.LEXPUBLI_CAPTURA_INTERESSE, "CANAIS": settings.LEXPUBLI_CANAIS,
            "RESPONSAVEL": settings.LEXPUBLI_RESPONSAVEL, "CONTATO": settings.LEXPUBLI_CONTATO}
