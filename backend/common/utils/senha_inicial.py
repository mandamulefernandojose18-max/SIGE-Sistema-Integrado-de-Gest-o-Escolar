"""Palavra-passe inicial (1.º acesso) dos utilizadores do SIGE.

O utilizador entra com o código ``escola.ordem`` (ver ``codigo_utilizador``) e, enquanto não escolher a sua
própria palavra-passe (``senha_redefinida=False``), com a senha inicial:

* ALUNO ..................... a data de nascimento no formato ``dd.mm.aaaa`` (ex.: ``05.03.2010``);
* todos os outros perfis .... o número de telefone registado na conta (ou na ficha do professor).

Se a pessoa não tiver o dado necessário (por exemplo, funcionário sem telefone), a senha inicial passa a ser o
próprio código, para que a conta nunca fique sem entrada. Depois do 1.º acesso cada um pode mudar a sua senha.
"""
import re


def _so_digitos(texto) -> str:
    return re.sub(r'\D', '', str(texto or ''))


def _telefone_normal(texto) -> str:
    """Só dígitos, sem o indicativo de Moçambique (+258 / 00258): 84 123 4567, +258841234567 e 841234567 coincidem."""
    d = _so_digitos(texto)
    if d.startswith('00258') and len(d) > 9:
        d = d[5:]
    elif d.startswith('258') and len(d) > 9:
        d = d[3:]
    return d


def _data_nascimento_do_aluno(usuario):
    if not getattr(usuario, 'aluno_id', None):
        return None
    from apps.alunos.models import Aluno
    return Aluno.objects.filter(id=usuario.aluno_id).values_list('data_nascimento', flat=True).first()


def _telefone_da_conta(usuario) -> str:
    tel = (getattr(usuario, 'telefone', '') or '').strip()
    if not tel and getattr(usuario, 'professor_id', None):
        from apps.professores.models import Professor
        tel = (Professor.objects.filter(id=usuario.professor_id).values_list('telefone', flat=True).first() or '').strip()
    return tel


def senha_inicial_de(usuario) -> str:
    """A senha inicial da conta, tal como é mostrada ao utilizador ('' se não houver dado para a formar)."""
    if getattr(usuario, 'role', '') == 'ALUNO':
        data = _data_nascimento_do_aluno(usuario)
        return data.strftime('%d.%m.%Y') if data else ''
    return _telefone_da_conta(usuario)


def senha_inicial_efectiva(usuario) -> str:
    """A senha inicial que vale hoje: a do perfil ou, na falta do dado, o código de acesso."""
    return senha_inicial_de(usuario) or (getattr(usuario, 'codigo_acesso', '') or '').strip()


def confere_senha_inicial(usuario, senha) -> bool:
    """True se ``senha`` é a senha inicial da conta (datas e telefones comparados só pelos dígitos)."""
    senha = str(senha or '').strip()
    if not senha:
        return False
    if getattr(usuario, 'role', '') == 'ALUNO':
        data = _data_nascimento_do_aluno(usuario)
        if data:
            return _so_digitos(senha) == data.strftime('%d%m%Y')
    else:
        tel = _telefone_normal(_telefone_da_conta(usuario))
        if tel:
            return _telefone_normal(senha) == tel
    cod = (getattr(usuario, 'codigo_acesso', '') or '').strip().lower()
    return bool(cod) and senha.lower() == cod


def definir_senha_inicial(usuario) -> str:
    """Grava (sem guardar o registo) a senha inicial na conta. Devolve a senha usada ('' se a conta ficou sem senha)."""
    senha = senha_inicial_efectiva(usuario)
    if senha:
        usuario.set_password(senha)
    else:
        usuario.set_unusable_password()
    return senha
