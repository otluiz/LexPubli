"""Registra as novidades dos concursos e posta no canal do Telegram (SPEC-0002
D15). De hora em hora ou 1x/dia, depois do processar_pistas.

    python manage.py publicar_novidades --simular
    python manage.py publicar_novidades
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from concursos.novidades import ErroTelegram, frescas, postar, registrar


class Command(BaseCommand):
    help = "Registra as novidades (RSS e painel) e posta as pendentes no canal do Telegram."

    def add_arguments(self, parser):
        parser.add_argument("--limite", type=int, default=5, help="máximo de posts por rodada (padrão: 5)")
        parser.add_argument("--simular", action="store_true", help="mostra os posts, sem gravar nem enviar")

    def handle(self, *args, limite, simular, **opts):
        if simular:
            with transaction.atomic():
                self.stdout.write(f"SIMULAÇÃO: {registrar()} novidade(s) seriam registradas")
                for n in [n for n in frescas() if n.telegram_em is None][:limite]:
                    self.stdout.write(f"\n{n.mensagem}\n")
                transaction.set_rollback(True)
            return
        self.stdout.write(f"{registrar()} novidade(s) registrada(s)")
        if not (settings.LEXPUBLI_TELEGRAM_TOKEN and settings.LEXPUBLI_CANAL_TELEGRAM):
            self.stdout.write("Telegram não configurado: nada postado")
            return
        if not settings.WAGTAILADMIN_BASE_URL.startswith("https://"):
            self.stdout.write("LEXPUBLI_BASE_URL não é https://: nada postado, o link não abriria para o leitor")
            return
        try:
            self.stdout.write(f"{postar(limite)} post(s) no Telegram")
        except ErroTelegram as exc:
            raise CommandError(f"o Telegram recusou: {exc}. O que faltou sai na próxima rodada") from None
