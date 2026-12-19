from django.core.management.base import BaseCommand, CommandError

from apps.assistente import ia


class Command(BaseCommand):
    help = 'Confirma que cada IA do Assistente com chave responde (uma pergunta mínima, sem dados do sistema).'

    def handle(self, *args, **options):
        prontas = ia.com_chave()
        if not prontas:
            self.stdout.write('IA do Assistente: DESLIGADA (sem chaves no servidor).')
            return
        falhas = []
        for ia_id in prontas:
            nome = f'{ia.IAS[ia_id]["nome"]} ({ia.modelo(ia_id)})'
            try:
                if not (ia.chamar(ia_id, 'Responde apenas com a palavra: ok') or '').strip():
                    falhas.append(f'{nome}: a resposta veio vazia')
                    continue
            except Exception as e:  # noqa: BLE001 — o motivo (chave errada, sem saldo…) tem de chegar a quem configurou
                falhas.append(f'{nome}: {type(e).__name__}: {str(e)[:200]}')
                continue
            self.stdout.write(f'IA do Assistente: {nome} ACTIVA e a responder.')
        if falhas:
            raise CommandError('O fornecedor recusou. ' + ' | '.join(falhas))
