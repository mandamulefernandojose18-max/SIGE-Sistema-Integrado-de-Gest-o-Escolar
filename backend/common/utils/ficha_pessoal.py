"""Ficha pessoal comum a funcionários da Secretaria e professores (mesma lógica de dados).

Campos: nome, género, data de nascimento, naturalidade, filiação (pai e mãe), categoria, área de formação,
NUIT, deficiência e fotografia (opcional, guardada como imagem comprimida em data URL).
"""
import re
from datetime import date

DEFICIENCIAS = [
    ('DV', 'Deficiência visual'), ('DAU', 'Deficiência auditiva'), ('DFM', 'Deficiência física/motora'),
    ('DI', 'Deficiência intelectual'), ('OUTRA', 'Outra deficiência'),
]
CODIGOS_DEFICIENCIA = {c for c, _ in DEFICIENCIAS}
FOTO_MAX_CARACTERES = 400_000  # ~300 KB de imagem; o navegador reduz a fotografia antes de enviar
_RE_FOTO = re.compile(r'^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$')


def limpar_texto(valor, maximo):
    return re.sub(r'\s+', ' ', str(valor or '')).strip()[:maximo]


def ler_ficha(dados):
    """Valida e normaliza os campos pessoais de um pedido. Devolve (campos, erro).

    Campos ausentes no pedido não aparecem no resultado (permite edição parcial).
    """
    campos = {}
    if 'genero' in dados:
        g = str(dados.get('genero') or '').strip().upper()[:1]
        if g not in ('M', 'F'):
            return None, 'Indique o género (Masculino ou Feminino).'
        campos['genero'] = g
    if 'data_nascimento' in dados:
        bruto = str(dados.get('data_nascimento') or '').strip()
        if not bruto:
            return None, 'Indique a data de nascimento.'
        try:
            d = date.fromisoformat(bruto)
        except ValueError:
            return None, 'Data de nascimento inválida.'
        hoje = date.today()
        if d >= hoje or d.year < 1930 or (hoje.year - d.year) < 15:
            return None, 'Data de nascimento fora do intervalo aceitável.'
        campos['data_nascimento'] = d
    for chave, maximo in (('naturalidade', 120), ('nome_pai', 255), ('nome_mae', 255),
                          ('categoria', 100), ('area_formacao', 150)):
        if chave in dados:
            campos[chave] = limpar_texto(dados.get(chave), maximo)
    if 'nuit' in dados:
        nuit = str(dados.get('nuit') or '').strip()
        if nuit and not re.fullmatch(r'\d{9}', nuit):
            return None, 'O NUIT deve ter exactamente 9 dígitos (só números).'
        campos['nuit'] = nuit
    if 'deficiencia' in dados:
        d = str(dados.get('deficiencia') or '').strip().upper()
        if d in ('', 'NENHUMA'):
            d = ''
        elif d not in CODIGOS_DEFICIENCIA:
            return None, 'Deficiência inválida.'
        campos['deficiencia'] = d
    if 'foto_base64' in dados:
        foto = str(dados.get('foto_base64') or '').strip()
        if foto and (len(foto) > FOTO_MAX_CARACTERES or not _RE_FOTO.match(foto)):
            return None, 'A fotografia deve ser uma imagem JPEG, PNG ou WebP até cerca de 300 KB.'
        campos['foto_base64'] = foto
    return campos, None
