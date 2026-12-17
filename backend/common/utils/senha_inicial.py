"""Palavra-passe inicial (1.º acesso) dos utilizadores do SIGE.

O utilizador entra com o código ``escola.ordem`` (ver ``codigo_utilizador``) e, enquanto não escolher a sua
própria palavra-passe (``senha_redefinida=False``), com a senha inicial.

Senha inicial ALEATÓRIA (v2.9.214)
----------------------------------
Cada conta nova recebe uma senha gerada ao acaso, no formato ``XXXX-XXXX`` (alfabeto sem 0/O, 1/I/L, para não
haver confusão ao ler no papel). Deixou de se formar com dados pessoais (data de nascimento, telefone), que
qualquer colega ou familiar conhece.

* A senha guarda-se no hash (como qualquer senha) E, **cifrada**, em ``Usuario.senha_inicial_cifrada``, só para a
  Direcção e o Super Admin a poderem entregar a quem ainda não entrou. A cópia apaga-se sozinha quando o
  utilizador escolhe a sua senha (``Usuario.save``): depois disso ela não existe em lado nenhum, a não ser o hash.
* Na entrada aceita-se a senha em maiúsculas ou minúsculas e com ou sem hífen.
* Contas anteriores a esta regra (sem cópia cifrada e ainda em 1.º acesso) mantêm a regra antiga (aluno: data de
  nascimento ``dd.mm.aaaa``; restantes: telefone) até serem convertidas com
  ``python manage.py gerar_senhas_iniciais_aleatorias --aplicar``.
* Se a cópia cifrada existir mas não puder ser lida (chave mudada), a senha inicial deixa de ser aceite
  (nunca se recai na regra antiga): repõe-se em «Gerir Senha».
"""
import base64
import hashlib
import re
import secrets

from django.conf import settings

# Sem 0/O, 1/I/L (confundem-se em papel e no ecrã).
ALFABETO = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
TAMANHO = 8


def gerar_senha_aleatoria() -> str:
    """Senha inicial nova no formato ``XXXX-XXXX`` (8 caracteres; ~39 bits)."""
    corpo = ''.join(secrets.choice(ALFABETO) for _ in range(TAMANHO))
    return f'{corpo[:4]}-{corpo[4:]}'


def _normalizar(texto) -> str:
    """Para comparar: maiúsculas e só letras e dígitos (ignora hífen, espaços e maiúsculas/minúsculas)."""
    return re.sub(r'[^A-Za-z0-9]', '', str(texto or '')).upper()


# --------------------------------------------------------------------------- cifra da cópia

def _fernet():
    from cryptography.fernet import Fernet
    segredo = getattr(settings, 'SENHA_INICIAL_CHAVE', '') or settings.SECRET_KEY
    chave = base64.urlsafe_b64encode(hashlib.sha256(('sige-senha-inicial|' + segredo).encode('utf-8')).digest())
    return Fernet(chave)


def cifrar(senha: str) -> str:
    return _fernet().encrypt(senha.encode('utf-8')).decode('ascii')


def decifrar(token: str):
    """A senha em claro, ou ``None`` se o texto cifrado não se consegue ler (chave diferente / dado corrompido)."""
    try:
        return _fernet().decrypt(token.encode('ascii')).decode('utf-8')
    except Exception:
        return None


# --------------------------------------------------------------------------- regra antiga (contas anteriores)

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
    """True se a conta tem a cópia cifrada da senha inicial aleatória (ou seja, já não usa a regra antiga)."""
    return bool(getattr(usuario, 'senha_inicial_cifrada', ''))


def senha_inicial_de(usuario) -> str:
    """A senha inicial da conta, tal como é entregue ao utilizador ('' se não houver)."""
    cifrada = getattr(usuario, 'senha_inicial_cifrada', '')
    if cifrada:
        return decifrar(cifrada) or ''
    return _senha_antiga_de(usuario)


def senha_inicial_efectiva(usuario) -> str:
    """A senha inicial que vale hoje: a aleatória ou, nas contas antigas, a regra antiga (ou o código de acesso)."""
    if tem_senha_aleatoria(usuario):
        return senha_inicial_de(usuario)
    return senha_inicial_de(usuario) or (getattr(usuario, 'codigo_acesso', '') or '').strip()


def confere_senha_inicial(usuario, senha) -> bool:
    """True se ``senha`` é a senha inicial da conta."""
    senha = str(senha or '').strip()
    if not senha:
        return False
    if tem_senha_aleatoria(usuario):
        valida = senha_inicial_de(usuario)
        return bool(valida) and _normalizar(senha) == _normalizar(valida)
    return _confere_senha_antiga(usuario, senha)


def garantir_senha_inicial(usuario) -> str:
    """Como ``definir_senha_inicial`` mas só gera se a conta ainda não tem senha aleatória.

    Para os pontos onde o código da conta muda (recodificação, auto-cura, sincronização): a senha aleatória não
    depende do código, por isso a que já foi entregue continua a valer. Contas antigas (regra antiga) convertem-se aqui."""
    if tem_senha_aleatoria(usuario) and senha_inicial_de(usuario):
        return senha_inicial_de(usuario)
    return definir_senha_inicial(usuario)


def definir_senha_inicial(usuario) -> str:
    """Gera uma senha inicial aleatória, grava-a no hash e na cópia cifrada (sem guardar o registo).

    Devolve a senha em claro (para mostrar uma vez, se for preciso). A conta fica em 1.º acesso."""
    senha = gerar_senha_aleatoria()
    usuario.set_password(senha)
    usuario.senha_inicial_cifrada = cifrar(senha)
    return senha
