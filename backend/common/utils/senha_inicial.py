"""Palavra-passe inicial (1.º acesso) dos utilizadores do SIGEIMA.

O utilizador entra com o código ``escola.ordem`` (ver ``codigo_utilizador``) e, enquanto não escolher a sua
própria palavra-passe (``senha_redefinida=False``), com a senha inicial.

Senha inicial por perfil
------------------------
* **Direcção da escola** (Administrador, Director, DAP, Chefe da Secretaria): senha inicial ALEATÓRIA (v2.9.216),
  no formato ``XXXX-XXXX`` (alfabeto sem 0/O, 1/I/L, para não haver confusão ao ler no papel). Guarda-se no hash E,
  **cifrada**, em ``Usuario.senha_inicial_cifrada``, só para o Super Admin e a Direcção a entregarem a quem ainda não
  entrou. A cópia apaga-se sozinha quando a pessoa escolhe a sua senha (``Usuario.save``). Na entrada aceita-se em
  maiúsculas ou minúsculas e com ou sem hífen.
* **Todos os outros** (alunos, encarregados, professores, funcionários): a regra de sempre — aluno: data de
  nascimento ``dd.mm.aaaa``; restantes: número de telefone; sem esse dado, o código de acesso. Podem trocá-la quando
  quiserem (e a janela de primeiro acesso, se estiver ligada, pede-o).
* Se a cópia cifrada de uma conta da Direcção existir mas não puder ser lida (chave mudada), a senha inicial deixa de
  ser aceite (nunca se recai na regra de sempre): repõe-se em «Gerir Senha».
* ``python manage.py gerar_senhas_iniciais_aleatorias`` converte as contas da Direcção que ainda tinham a regra
  antiga e, com ``--repor-regra-antiga``, devolve os restantes perfis à regra de sempre."""
import base64
import hashlib
import re
import secrets

from django.conf import settings

# Perfis da Direcção da escola: só estes têm senha inicial aleatória (os restantes entram com a regra de sempre).
ROLES_DIRECCAO = frozenset({'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'CHEFE_SECRETARIA'})

# Contas com senha inicial aleatória: a Direcção e os docentes só de planos de aula (credenciais geradas pelo sistema).
ROLES_SENHA_ALEATORIA = ROLES_DIRECCAO | {'DOCENTE_PLANOS'}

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

def _fernet(proposito='sige-senha-inicial'):
    from cryptography.fernet import Fernet
    segredo = getattr(settings, 'SENHA_INICIAL_CHAVE', '') or settings.SECRET_KEY
    chave = base64.urlsafe_b64encode(hashlib.sha256((proposito + '|' + segredo).encode('utf-8')).digest())
    return Fernet(chave)


def cifrar(senha: str, proposito='sige-senha-inicial') -> str:
    return _fernet(proposito).encrypt(senha.encode('utf-8')).decode('ascii')


def decifrar(token: str, proposito='sige-senha-inicial'):
    """A senha em claro, ou ``None`` se o texto cifrado não se consegue ler (chave diferente / dado corrompido)."""
    try:
        return _fernet(proposito).decrypt(token.encode('ascii')).decode('utf-8')
    except Exception:
        return None


# Cópia da senha ACTUAL (a que a pessoa escolheu), só para o Super Admin a poder recuperar se ela a esquecer.
# Decisão do dono do sistema (v2.9.219). Chave derivada com outro «propósito»; nunca é serializada para a API de
# utilizadores; só o Cofre do Super Admin a lê. Contas SUPERADMIN nunca a guardam.
PROPOSITO_VISIVEL = 'sige-senha-visivel'


def cifrar_visivel(senha: str) -> str:
    return cifrar(senha, PROPOSITO_VISIVEL)


def decifrar_visivel(token: str):
    return decifrar(token, PROPOSITO_VISIVEL) if token else None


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

def e_direccao(usuario) -> bool:
    """True se a conta é da Direcção da escola (a única com senha inicial aleatória)."""
    return getattr(usuario, 'role', '') in ROLES_DIRECCAO


def tem_senha_aleatoria(usuario) -> bool:
    """True se a conta tem senha inicial aleatória e a respectiva cópia cifrada."""
    return getattr(usuario, 'role', '') in ROLES_SENHA_ALEATORIA and bool(getattr(usuario, 'senha_inicial_cifrada', ''))


def regra_senha_inicial(usuario, consultar=True) -> str:
    """Como a pessoa entra no 1.º acesso, em texto (para ecrãs e mensagens; nunca a senha em si).

    `consultar=False` não vai à base de dados (para listas grandes): dá a regra geral do perfil."""
    if e_direccao(usuario):
        return 'a senha inicial aleatória que a escola lhe entregou (formato XXXX-XXXX)'
    if getattr(usuario, 'role', '') == 'ALUNO':
        if not consultar or _data_nascimento_do_aluno(usuario):
            return 'a data de nascimento (dd.mm.aaaa)'
        return 'o código de acesso'
    if not consultar:
        return 'o número de telefone (ou, sem telefone, o código de acesso)'
    if _telefone_normal(_telefone_da_conta(usuario)):
        return 'o número de telefone'
    return 'o código de acesso'


def senha_inicial_de(usuario) -> str:
    """A senha inicial da conta, tal como é entregue ao utilizador ('' se não houver)."""
    if tem_senha_aleatoria(usuario):
        return decifrar(usuario.senha_inicial_cifrada) or ''
    return _senha_antiga_de(usuario)


def senha_inicial_efectiva(usuario) -> str:
    """A senha inicial que vale hoje: a aleatória (Direcção) ou a regra de sempre (data de nascimento, telefone, código)."""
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
    """Como ``definir_senha_inicial`` mas não muda a senha aleatória já entregue (Direcção).

    Para os pontos onde o código da conta muda (recodificação, auto-cura, sincronização): a senha aleatória não
    depende do código, por isso a que já foi entregue continua a valer."""
    if tem_senha_aleatoria(usuario) and senha_inicial_de(usuario):
        return senha_inicial_de(usuario)
    return definir_senha_inicial(usuario)


def definir_senha_inicial(usuario) -> str:
    """Põe a conta na senha inicial do seu perfil (sem guardar o registo) e devolve-a.

    Direcção: gera uma senha aleatória, grava-a no hash e na cópia cifrada. Restantes perfis: a regra de sempre
    (aluno: data de nascimento dd.mm.aaaa; restantes: telefone; sem esse dado, o código de acesso) e nenhuma cópia
    cifrada. A conta fica em 1.º acesso."""
    if getattr(usuario, 'role', '') in ROLES_SENHA_ALEATORIA:
        senha = gerar_senha_aleatoria()
        usuario.set_password(senha)
        usuario.senha_inicial_cifrada = cifrar(senha)
        return senha
    usuario.senha_inicial_cifrada = ''
    senha = senha_inicial_efectiva(usuario)
    if senha:
        usuario.set_password(senha)
    else:
        usuario.set_unusable_password()
    return senha


def senhas_em_lote(usuarios):
    """Para o Cofre/exportação do Super Admin: ``{id: (senha, tipo)}`` com poucas consultas à base de dados.

    ``tipo``: ``'actual'`` (a que a pessoa escolheu, da cópia cifrada), ``'inicial'`` (a conta ainda está no 1.º acesso)
    ou ``''`` (a pessoa mudou-a antes de existir a cópia: já não se consegue ler, repõe-se em Gerir Senha).
    Contas SUPERADMIN nunca devolvem senha."""
    usuarios = list(usuarios)
    datas, telefones = {}, {}
    ids_alunos = {u.aluno_id for u in usuarios if getattr(u, 'role', '') == 'ALUNO' and u.aluno_id}
    if ids_alunos:
        from apps.alunos.models import Aluno
        datas = dict(Aluno.objects.filter(id__in=ids_alunos).values_list('id', 'data_nascimento'))
    ids_prof = {u.professor_id for u in usuarios if getattr(u, 'professor_id', None) and not (u.telefone or '').strip()}
    if ids_prof:
        from apps.professores.models import Professor
        telefones = dict(Professor.objects.filter(id__in=ids_prof).values_list('id', 'telefone'))

    def _regra_de_sempre(u):
        if u.role == 'ALUNO':
            d = datas.get(u.aluno_id)
            return d.strftime('%d.%m.%Y') if d else ''
        return (u.telefone or '').strip() or (telefones.get(u.professor_id) or '').strip()

    res = {}
    for u in usuarios:
        if u.role == 'SUPERADMIN':
            res[u.id] = ('', '')
            continue
        visivel = decifrar_visivel(getattr(u, 'senha_visivel_cifrada', ''))
        if visivel:
            res[u.id] = (visivel, 'inicial' if not u.senha_redefinida else 'actual')
        elif u.senha_redefinida:
            res[u.id] = ('', '')
        elif tem_senha_aleatoria(u):
            res[u.id] = (decifrar(u.senha_inicial_cifrada) or '', 'inicial')
        else:
            res[u.id] = (_regra_de_sempre(u) or (u.codigo_acesso or '').strip(), 'inicial')
    return res
