"""Converte as contas que ainda estão no 1.º acesso para uma senha inicial ALEATÓRIA.

Até esta regra, a senha inicial era a data de nascimento (aluno) ou o telefone (restantes), que muita gente
conhece. Por omissão NÃO altera nada (ensaio): mostra quantas contas seriam convertidas, por perfil e escola.
Com --aplicar gera para cada uma uma senha nova; as senhas ficam cifradas e consultam-se no Cofre da Direcção
(coluna «Senha inicial») e na «Folha de acessos» da turma. Este comando NUNCA imprime senhas.

- Só toca em contas com ``senha_redefinida=False`` (quem já escolheu a sua senha não é afectado).
- Contas SUPERADMIN ficam sempre de fora; contas inactivas também (--incluir-inactivas para as incluir).
- Contas que já têm senha aleatória não são tocadas (a menos que use --refazer).
"""
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Usuario
from common.utils.senha_inicial import definir_senha_inicial, tem_senha_aleatoria


class Command(BaseCommand):
    help = 'Converte contas em 1.º acesso para senha inicial aleatória (ensaio por omissão; use --aplicar).'

    def add_arguments(self, parser):
        parser.add_argument('--aplicar', action='store_true', help='Grava as senhas novas (sem isto só mostra o que faria).')
        parser.add_argument('--escola', default='', help='Só as contas desta escola (código da escola ou id).')
        parser.add_argument('--refazer', action='store_true', help='Gera outra também às contas que já têm senha aleatória.')
        parser.add_argument('--incluir-inactivas', action='store_true', help='Inclui contas inactivas.')

    def handle(self, *args, **opcoes):
        qs = Usuario.objects.filter(senha_redefinida=False).exclude(role='SUPERADMIN').select_related('escola')
        if not opcoes['incluir_inactivas']:
            qs = qs.filter(is_active=True, ativo=True)
        escola = (opcoes['escola'] or '').strip()
        if escola:
            from django.db.models import Q
            filtro = Q(escola__codigo_escola__iexact=escola)
            try:
                import uuid
                filtro |= Q(escola_id=uuid.UUID(escola))
            except ValueError:
                pass
            qs = qs.filter(filtro)

        por_perfil, por_escola, feitas, ignoradas = Counter(), Counter(), 0, 0
        with transaction.atomic():
            for u in qs.iterator():
                if tem_senha_aleatoria(u) and not opcoes['refazer']:
                    ignoradas += 1
                    continue
                por_perfil[u.role] += 1
                por_escola[(u.escola.codigo_escola if u.escola_id else '—')] += 1
                if opcoes['aplicar']:
                    definir_senha_inicial(u)
                    u.senha_redefinida = False
                    u.save(update_fields=['password', 'senha_redefinida'])
                    feitas += 1

        total = sum(por_perfil.values())
        for perfil, n in sorted(por_perfil.items()):
            self.stdout.write(f'  {perfil}: {n}')
        for cod, n in sorted(por_escola.items()):
            self.stdout.write(f'  escola {cod}: {n}')
        if opcoes['aplicar']:
            self.stdout.write(self.style.SUCCESS(
                f'Convertidas: {feitas} (já com senha aleatória, ignoradas: {ignoradas}). '
                'As senhas consultam-se no Cofre da Direcção e na Folha de acessos.'))
        else:
            self.stdout.write(self.style.NOTICE(
                f'Ensaio: {total} contas seriam convertidas (já aleatórias: {ignoradas}). Nada foi alterado; use --aplicar.'))
