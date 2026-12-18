"""Encarregado de Educação do aluno: parentesco, nome automático, código de acesso e conta do Portal.

Regras (Sugestões de melhoria 2):
- Ao cadastrar o aluno gera-se também o código do encarregado (``EE`` + código do aluno), que dá o mesmo acesso
  ao Portal do aluno, isto é, ao do seu educando.
- Parentesco: Pai, Mãe, Eu próprio, Irmão/Irmã, Tio/Tia, Sobrinho/Sobrinha, Avô/Avó ou Outro. Pai/Mãe preenchem o nome
  a partir dos dados do aluno; «Eu próprio» usa os dados do próprio aluno; os restantes escrevem-se à mão.
  A profissão do encarregado é registada.
"""

PREFIXO = 'EE'


def codigo_do_encarregado(aluno):
    from common.utils.codigo_utilizador import codigo_de_entrada
    return f'{PREFIXO}{codigo_de_entrada(aluno.matricula)}' if aluno.matricula else ''


def nome_do_encarregado(aluno):
    """Nome do encarregado segundo o parentesco; ``None`` quando o nome se escreve à mão."""
    p = (aluno.encarregado_parentesco or '').upper()
    if p == 'PAI':
        return (aluno.pai or '').strip() or None
    if p == 'MAE':
        return (aluno.mae or '').strip() or None
    if p == 'PROPRIO':
        return f'{aluno.nome} {aluno.apelido or ""}'.strip()
    return None


def aplicar_parentesco(dados):
    """Preenche ``nome_responsavel`` a partir do parentesco (dicionário de dados validados)."""
    class _A:  # visão mínima só com o que a regra usa
        pass
    a = _A()
    a.encarregado_parentesco = dados.get('encarregado_parentesco', '')
    a.pai, a.mae = dados.get('pai'), dados.get('mae')
    a.nome, a.apelido = dados.get('nome', ''), dados.get('apelido')
    nome = nome_do_encarregado(a)
    if nome:
        dados['nome_responsavel'] = nome
    return dados


def sincronizar_encarregado(aluno):
    """Garante o código do encarregado e a conta ENCARREGADO ligada ao educando. Idempotente."""
    from django.db import transaction
    from apps.accounts.models import Usuario

    codigo = codigo_do_encarregado(aluno)
    if not codigo:
        return None
    nome_auto = nome_do_encarregado(aluno)
    campos = []
    if nome_auto and aluno.nome_responsavel != nome_auto:
        aluno.nome_responsavel = nome_auto
        campos.append('nome_responsavel')
    if aluno.codigo_encarregado != codigo:
        aluno.codigo_encarregado = codigo
        campos.append('codigo_encarregado')
    if campos:
        type(aluno).objects.filter(pk=aluno.pk).update(**{c: getattr(aluno, c) for c in campos})

    nome = (aluno.nome_responsavel or '').strip() or f'Encarregado de {aluno.nome}'
    from apps.crm.models import VinculoEncarregado
    with transaction.atomic():
        # A conta liga-se ao educando só pelo vínculo (nunca por `aluno_id`, que identifica a conta do próprio aluno).
        u = Usuario.objects.filter(role='ENCARREGADO', codigo_acesso__startswith=PREFIXO,
                                   vinculos_educandos__aluno=aluno).first()
        if not u:
            u = Usuario.objects.create_user(
                email=f'enc.{str(aluno.id)[:8].lower()}@sige.edu.mz', password=codigo, nome=nome,
                role='ENCARREGADO', escola=aluno.escola, telefone=aluno.contato_responsavel or '',
                codigo_acesso=codigo, senha_redefinida=False)
        else:
            mudou = False
            if u.codigo_acesso != codigo:
                u.codigo_acesso = codigo
                if not u.senha_redefinida:
                    from common.utils.senha_inicial import garantir_senha_inicial
                    garantir_senha_inicial(u)
                mudou = True
            if u.nome != nome:
                u.nome, mudou = nome, True
            if u.escola_id != aluno.escola_id:
                u.escola, mudou = aluno.escola, True
            if mudou:
                u.save()
        VinculoEncarregado.objects.get_or_create(escola=aluno.escola, usuario=u, aluno=aluno)
    return u
