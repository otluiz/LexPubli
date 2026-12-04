"""Avisa por e-mail quem acompanha um concurso que mudou (SPEC-0002). 1x/dia,
depois do processar_pistas.

    python manage.py avisar_interessados
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from concursos.interesse import avisar, limpar


class Command(BaseCommand):
    help = "Envia os avisos de mudança de concurso e apaga os pedidos não confirmados em 7 dias."

    def handle(self, *args, **opts):
        r = limpar()                         # também com a captura desligada: o prazo é promessa da política
        self.stdout.write(f"apagados: {r['vencidos']} pedido(s) vencido(s), {r['apagados']} inscrição(ões) encerrada(s)")
        if not settings.LEXPUBLI_CAPTURA_INTERESSE:
            self.stdout.write("LEXPUBLI_CAPTURA_INTERESSE desligada: nada a enviar")
            return
        r = avisar()
        self.stdout.write(f"{r['enviados']} aviso(s) enviado(s), {r['falhas']} falha(s)")
        if r["falhas"]:
            raise CommandError("houve falha de envio; os avisos que faltaram saem na próxima rodada")
