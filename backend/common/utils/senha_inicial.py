"""Palavra-passe inicial (1.Âº acesso) dos utilizadores do SIGE.

O utilizador entra com o cÃ³digo ``escola.ordem`` (ver ``codigo_utilizador``) e, enquanto nÃ£o escolher a sua
prÃ³pria palavra-passe (``senha_redefinida=False``), com a senha inicial.

Senha inicial ALEATÃ“RIA (v2.9.214)
----------------------------------
Cada conta nova recebe uma senha gerada ao acaso, no formato ``XXXX-XXXX`` (alfabeto sem 0/O, 1/I/L, para nÃ£o
haver confusÃ£o ao ler no papel). Deixou de se formar com dados pessoais (data de nascimento, telefone), que
qualquer colega ou familiar conhece.

* A senha guarda-se no hash (como qualquer senha) E, **cifrada**, em ``Usuario.senha_inicial_cifrada``, sÃ³ para a
  DirecÃ§Ã£o e o Super Admin a poderem entregar a quem ainda nÃ£o entrou. A cÃ³pia apaga-se sozinha quando o
  utilizador escolhe a sua senha (``Usuario.save``): depois disso ela nÃ£o existe em lado nenhum, a nÃ£o ser o hash.
* Na entrada aceita-se a senha em maiÃºsculas ou minÃºsculas e com ou sem hÃ­fen.
* Contas anteriores a esta regra (sem cÃ³pia cifrada e ainda em 1.Âº acesso) mantÃªm a regra antiga (aluno: data de
  nascimento ``dd.mm.aaaa``; restantes: telefone) atÃ© serem convertidas com
  ``python manage.py gerar_senhas_iniciais_aleatorias --aplicar``.
* Se a cÃ³pia cifrada existir mas nÃ£o puder ser lida (chave mudada), a senha inicial deixa de ser aceite
  (nunca se recai na regra antiga): repÃµe-se em Â«Gerir SenhaÂ».
"""
import base64
import hashlib
import re
import secrets

from django.conf import settings

# Sem 0/O, 1/I/L (confundem-se em papel e no ecrÃ£).
ALFABETO = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
TAMANHO = 8


def gerar_senha_aleatoria() -> str:
    """Senha inicial nova no formato ``XXXX-XXXX`` (8 caracteres; ~39 bits)."""
    corpo = ''.join(secrets.choice(ALFABETO) for _ in range(TAMANHO))
    return f'{corpo[:4]}-{corpo[4:]}'


def _normalizar(texto) -> str:
    """Para comparar: maiÃºsculas e sÃ³ letras e dÃ­gitos (ignora hÃ­fen, espaÃ§os e maiÃºsculas/minÃºsculas)."""
    return re.sub(r'[^A-Za-z0-9]', '', str(texto or '')).upper()


# --------------------------------------------------------------------------- cifra da cÃ³pia

def _fernet():
    from cryptography.fernet import Fernet
    segredo = getattr(settings, 'SENHA_INICIAL_CHAVE', '') or settings.SECRET_KEY
    chave = base64.urlsafe_b64encode(hashlib.sha256(('sige-senha-inicial|' + segredo).encode('utf-8')).digest())
    return Fernet(chave)


def cifrar(senha: str) -> str:
    return _fernet().encrypt(senha.encode('utf-8')).decode('ascii')


def decifrar(token: str):
    """A senha em claro, ou ``None`` se o texto cifrado nÃ£o se consegue ler (chave diferente / dado corrompido)."""
    try:
        return _fernet().decrypt(token.encode('ascii')).decode('utf-8')
    except Exception:
        return None


# --------------------------------------------------------------------------- regra antiga (contas anteriores)

def _so_digitos(texto) -> str:
    return re.sub(r'\D', '', str(texto or ''))


def _telefone_normal(texto) -> str:
    """SÃ³ dÃ­gitos, sem o indicativo de MoÃ§ambique (+258 / 00258): 84 123 4567, +258841234567 e 841234567 coincidem."""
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


def _senha_antiga_de(usuario) -> str:
    if getattr(usuario, 'role', '') == 'ALUNO':
        data = _data_nascimento_do_aluno(usuario)
        return data.strftime('%d.%m.%Y') if data else ''
    return _telefone_da_conta(usuario)


def _confere_senha_antiga(usuario, senha: str) -> bool:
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


# --------------------------------------------------------------------------- API

def tem_senha_aleatoria(usuario) -> bool:
    """True se a conta tem a cÃ³pia cifrada da senha inicial aleatÃ³ria (ou seja, jÃ¡ nÃ£o usa a regra antiga)."""
    return bool(getattr(usuario, 'senha_inicial_cifrada', ''))


def senha_inicial_de(usuario) -> str:
    """A senha inicial da conta, tal como Ã© entregue ao utilizador ('' se nÃ£o houver)."""
    cifrada = getattr(usuario, 'senha_inicial_cifrada', '')
    if cifrada:
        return decifrar(cifrada) or ''
    return _senha_antiga_de(usuario)


def senha_inicial_efectiva(usuario) -> str:
    """A senha inicial que vale hoje: a aleatÃ³ria ou, nas contas antigas, a regra antiga (ou o cÃ³digo de acesso)."""
    if tem_senha_aleatoria(usuario):
        return senha_inicial_de(usuario)
    return senha_inicial_de(usuario) or (getattr(usuario, 'codigo_acesso', '') or '').strip()


def confere_senha_inicial(usuario, senha) -> bool:
    """True se ``senha`` Ã© a senha inicial da conta."""
    senha = str(senha or '').strip()
    if not senha:
        return False
    if tem_senha_aleatoria(usuario):
        valida = senha_inicial_de(usuario)
        return bool(valida) and _normalizar(senha) == _normalizar(valida)
    return _confere_senha_antiga(usuario, senha)


def garantir_senha_inicial(usuario) -> str:
    """Como ``definir_senha_inicial`` mas sÃ³ gera se a conta ainda nÃ£o tem senha aleatÃ³ria.

    Para os pontos onde o cÃ³digo da conta muda (recodificaÃ§Ã£o, auto-cura, sincronizaÃ§Ã£o): a senha aleatÃ³ria nÃ£o
    depende do cÃ³digo, por isso a que jÃ¡ foi entregue continua a valer. Contas antigas (regra antiga) convertem-se aqui."""
    if tem_senha_aleatoria(usuario) and senha_inicial_de(usuario):
        return senha_inicial_de(usuario)
    return definir_senha_inicial(usuario)


def definir_senha_inicial(usuario) -> str:
    """Gera uma senha inicial aleatÃ³ria, grava-a no hash e na cÃ³pia cifrada (sem guardar o registo).

    Devolve a senha em claro (para mostrar uma vez, se for preciso). A conta fica em 1.Âº acesso."""
    senha = gerar_senha_aleatoria()
    usuario.set_password(senha)
    usuario.senha_inicial_cifrada = cifrar(senha)
    return senha
