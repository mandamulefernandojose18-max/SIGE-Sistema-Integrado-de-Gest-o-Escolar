"""Ajusta a senha inicial das contas que ainda estão no 1.º acesso ao perfil de cada uma.

Regra: só a **Direcção** da escola (Administrador, Director, DAP, Chefe da Secretaria) tem senha inicial ALEATÓRIA
(formato XXXX-XXXX, cifrada para o Cofre da Direcção). Todos os outros perfis (alunos, encarregados, professores,
funcionários) entram com a regra de sempre: data de nascimento (aluno), telefone ou, sem esse dado, o código.

Por omissão NÃO altera nada (ensaio): mostra quantas contas seriam mexidas, por perfil e escola.

- ``--aplicar``: converte as contas da Direcção que ainda tinham a regra antiga (senha aleatória nova para cada uma).
- ``--repor-regra-antiga``: devolve à regra de sempre as contas que NÃO são da Direcção e que tinham recebido uma
  senha aleatória (apaga a cópia cifrada e repõe a senha pela data de nascimento / telefone / código).
- Só toca em contas com ``senha_redefinida=False`` (quem já escolheu a sua senha não é afectado).
- SUPERADMIN fica sempre de fora; contas inactivas também (--incluir-inactivas para as incluir).
- Este comando NUNCA imprime senhas.
"""
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Usuario
from common.utils.senha_inicial import definir_senha_inicial, e_direccao, tem_senha_aleatoria


class Command(BaseCommand):
    help = ('Senha inicial por perfil: aleatória só na Direcção; regra de sempre nos restantes '
            '(ensaio por omissão; use --aplicar ou --repor-regra-antiga).')

    def add_arguments(self, parser):
        parser.add_argument('--aplicar', action='store_true',
                            help='Converte para senha aleatória as contas da Direcção que ainda a não têm.')
        parser.add_argument('--repor-regra-antiga', action='store_true', dest='repor_regra_antiga',
                            help='Devolve à regra de sempre as contas fora da Direcção que têm senha aleatória.')
        parser.add_argument('--escola', default='', help='Só as contas desta escola (código da escola ou id).')
        parser.add_argument('--refazer', action='store_true',
                            help='Gera outra senha também às contas da Direcção que já têm senha aleatória.')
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

        aplicar, repor = opcoes['aplicar'], opcoes['repor_regra_antiga']
        convertidas, repostas = Counter(), Counter()
        por_escola, feitas_dir, feitas_rep, ignoradas = Counter(), 0, 0, 0
        with transaction.atomic():
            for u in qs.iterator():
                cod_escola = u.escola.codigo_escola if u.escola_id else '—'
                if e_direccao(u):
                    if tem_senha_aleatoria(u) and not opcoes['refazer']:
                        ignoradas += 1
                        continue
                    convertidas[u.role] += 1
                    por_escola[cod_escola] += 1
                    if aplicar:
                        definir_senha_inicial(u)
                        u.save(update_fields=['password', 'senha_redefinida'])
                        feitas_dir += 1
                elif u.senha_inicial_cifrada:
                    repostas[u.role] += 1
                    por_escola[cod_escola] += 1
                    if repor:
                        definir_senha_inicial(u)               # regra de sempre; apaga a cópia cifrada
                        u.save(update_fields=['password', 'senha_redefinida'])
                        feitas_rep += 1

        self.stdout.write('Direcção (senha aleatória):')
        for perfil, n in sorted(convertidas.items()):
            self.stdout.write(f'  {perfil}: {n}')
        self.stdout.write('Outros perfis com senha aleatória a devolver à regra de sempre:')
        for perfil, n in sorted(repostas.items()):
            self.stdout.write(f'  {perfil}: {n}')
        for cod, n in sorted(por_escola.items()):
            self.stdout.write(f'  escola {cod}: {n}')
        if aplicar or repor:
            self.stdout.write(self.style.SUCCESS(
                f'Direcção convertida: {feitas_dir} (já aleatórias, ignoradas: {ignoradas}). '
                f'Devolvidas à regra de sempre: {feitas_rep}. As senhas da Direcção consultam-se no Cofre.'))
        else:
            self.stdout.write(self.style.NOTICE(
                f'Ensaio: {sum(convertidas.values())} contas da Direcção seriam convertidas (já aleatórias: {ignoradas}); '
                f'{sum(repostas.values())} contas de outros perfis voltariam à regra de sempre. '
                'Nada foi alterado; use --aplicar e/ou --repor-regra-antiga.'))
