"""Ficha pessoal comum a funcionários da Secretaria e professores (mesma lógica de dados).

Obrigatórios: género, data de nascimento, naturalidade (província e distrito), filiação (pai e mãe), documento de
identificação (tipo e número), categoria, área de formação e NUIT. Opcionais: deficiência, fotografia, validade e local
de emissão do documento, estado civil, habilitações, data de admissão, morada, nº de segurança social (INSS) e
contacto de emergência. A fotografia é guardada como imagem comprimida em data URL.
"""
import re
from datetime import date

from common.utils.catalogos_pessoal import DEFICIENCIA_LEGADO, categorias_activas, deficiencias_activas
from common.utils.geografia_mocambique import DISTRITOS_POR_PROVINCIA, PROVINCIAS_MOCAMBIQUE, TIPOS_DOCUMENTO

ESTADOS_CIVIS = ['Solteiro(a)', 'Casado(a)', 'União de facto', 'Divorciado(a)', 'Viúvo(a)']
HABILITACOES = ['Ensino Primário', 'Ensino Básico', 'Ensino Médio', 'Bacharelato', 'Licenciatura', 'Mestrado', 'Doutoramento']
FOTO_MAX_CARACTERES = 400_000  # ~300 KB de imagem; o navegador reduz a fotografia antes de enviar
_RE_FOTO = re.compile(r'^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$')
_RE_DOC = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 /.\-]{3,29}$')


# Campos da ficha (a categoria usa a chave do modelo: «categoria» no funcionário, «carreira» no professor)
CAMPOS = ('genero', 'data_nascimento', 'naturalidade_provincia', 'naturalidade', 'nome_pai', 'nome_mae', 'tipo_documento',
          'numero_documento', 'documento_validade', 'documento_local_emissao', 'area_formacao', 'nuit', 'deficiencia',
          'estado_civil', 'habilitacoes', 'data_admissao', 'morada', 'numero_inss', 'contacto_emergencia')
OBRIGATORIOS = {
    'genero': 'o género', 'data_nascimento': 'a data de nascimento', 'naturalidade_provincia': 'a província da naturalidade',
    'naturalidade': 'o distrito da naturalidade', 'nome_pai': 'o nome do pai', 'nome_mae': 'o nome da mãe',
    'tipo_documento': 'o tipo de documento de identificação', 'numero_documento': 'o número do documento de identificação',
    'categoria': 'a categoria', 'area_formacao': 'a área de formação', 'nuit': 'o NUIT',
}


def limpar_texto(valor, maximo):
    return re.sub(r'\s+', ' ', str(valor or '')).strip()[:maximo]


def _data(bruto, rotulo, passado=True):
    try:
        d = date.fromisoformat(str(bruto).strip())
    except ValueError:
        return None, f'{rotulo} inválida.'
    if passado and d > date.today():
        return None, f'{rotulo} não pode estar no futuro.'
    return d, None


def ler_ficha(dados, escola=None, publico='SECRETARIA', categoria_chave='categoria', validar_categoria=True):
    """Valida e normaliza os campos pessoais de um pedido. Devolve (campos, erro).

    Campos ausentes no pedido não aparecem no resultado (permite edição parcial). Com `escola`, a categoria e a
    deficiência têm de existir (e estar activas) nos catálogos da escola.
    """
    campos = {}
    if 'genero' in dados:
        g = str(dados.get('genero') or '').strip().upper()[:1]
        if g not in ('M', 'F'):
            return None, 'Indique o género (Masculino ou Feminino).'
        campos['genero'] = g
    if 'data_nascimento' in dados:
        d, erro = _data(dados.get('data_nascimento'), 'Data de nascimento')
        if erro:
            return None, erro
        if d.year < 1930 or (date.today().year - d.year) < 15:
            return None, 'Data de nascimento fora do intervalo aceitável.'
        campos['data_nascimento'] = d
    if 'naturalidade_provincia' in dados or 'naturalidade' in dados:
        prov = limpar_texto(dados.get('naturalidade_provincia'), 100)
        dist = limpar_texto(dados.get('naturalidade'), 120)
        if prov not in PROVINCIAS_MOCAMBIQUE:
            return None, 'Escolha a província da naturalidade.'
        if dist not in DISTRITOS_POR_PROVINCIA.get(prov, []):
            return None, 'Escolha o distrito da naturalidade (da província indicada).'
        campos['naturalidade_provincia'], campos['naturalidade'] = prov, dist
    for chave, maximo in (('nome_pai', 255), ('nome_mae', 255), ('area_formacao', 150), ('documento_local_emissao', 120),
                          ('morada', 255), ('numero_inss', 30), ('contacto_emergencia', 255)):
        if chave in dados:
            campos[chave] = limpar_texto(dados.get(chave), maximo)
    if 'tipo_documento' in dados:
        t = limpar_texto(dados.get('tipo_documento'), 100)
        if t not in TIPOS_DOCUMENTO:
            return None, 'Escolha o tipo de documento de identificação.'
        campos['tipo_documento'] = t
    if 'numero_documento' in dados:
        n = limpar_texto(dados.get('numero_documento'), 100)
        if not _RE_DOC.match(n):
            return None, 'Número do documento de identificação inválido (4 a 30 letras, números, espaços, / . ou -).'
        campos['numero_documento'] = n
    if 'documento_validade' in dados:
        bruto = str(dados.get('documento_validade') or '').strip()
        if bruto:
            d, erro = _data(bruto, 'Validade do documento', passado=False)
            if erro:
                return None, erro
            campos['documento_validade'] = d
        else:
            campos['documento_validade'] = None
    if 'data_admissao' in dados:
        bruto = str(dados.get('data_admissao') or '').strip()
        if bruto:
            d, erro = _data(bruto, 'Data de admissão')
            if erro:
                return None, erro
            campos['data_admissao'] = d
        else:
            campos['data_admissao'] = None
    if 'estado_civil' in dados:
        e = limpar_texto(dados.get('estado_civil'), 30)
        if e and e not in ESTADOS_CIVIS:
            return None, 'Estado civil inválido.'
        campos['estado_civil'] = e
    if 'habilitacoes' in dados:
        h = limpar_texto(dados.get('habilitacoes'), 100)
        if h and h not in HABILITACOES:
            return None, 'Habilitações literárias inválidas.'
        campos['habilitacoes'] = h
    if categoria_chave in dados:
        c = limpar_texto(dados.get(categoria_chave), 100)
        if c and escola is not None and validar_categoria and c not in categorias_activas(escola, publico):
            return None, 'Categoria inexistente ou desactivada. A Direcção gere as categorias em «Categorias e Deficiências».'
        campos[categoria_chave] = c
    if 'nuit' in dados:
        nuit = str(dados.get('nuit') or '').strip()
        if nuit and not re.fullmatch(r'\d{9}', nuit):
            return None, 'O NUIT deve ter exactamente 9 dígitos (só números).'
        campos['nuit'] = nuit
    if 'deficiencia' in dados:
        d = limpar_texto(dados.get('deficiencia'), 100)
        d = DEFICIENCIA_LEGADO.get(d.upper(), d)
        if d.casefold() == 'nenhuma':
            d = ''
        if d and escola is not None and d not in deficiencias_activas(escola):
            return None, 'Deficiência inexistente ou desactivada. A Direcção gere os tipos em «Categorias e Deficiências».'
        campos['deficiencia'] = d
    if 'foto_base64' in dados:
        foto = str(dados.get('foto_base64') or '').strip()
        if foto and (len(foto) > FOTO_MAX_CARACTERES or not _RE_FOTO.match(foto)):
            return None, 'A fotografia deve ser uma imagem JPEG, PNG ou WebP até cerca de 300 KB.'
        if foto:
            from common.utils import foto_meio_corpo
            recusa = foto_meio_corpo.verificar_foto(foto)
            if recusa:
                return None, recusa
        campos['foto_base64'] = foto
    return campos, None
