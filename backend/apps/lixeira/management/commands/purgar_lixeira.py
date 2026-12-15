from django.core.management.base import BaseCommand

from apps.lixeira.services import purgar_expirados


class Command(BaseCommand):
    help = 'Elimina de vez os itens da lixeira cujo prazo de retenção expirou.'

    def handle(self, *args, **opts):
        self.stdout.write(f'{purgar_expirados()} item(ns) expirado(s) eliminado(s).')
