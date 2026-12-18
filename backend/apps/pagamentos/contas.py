"""Contas de pagamento de cada escola: validação e leitura. Só existe o que a escola cadastrou."""
import re

from rest_framework import serializers

from .models import ContasPagamentoEscola

CAMPOS = ('numerario_aceita', 'numerario_local', 'pos_aceita', 'mpesa_numero', 'mpesa_titular', 'emola_numero', 'emola_titular', 'bancos')
VAZIO = {'bancos': [], 'numerario_aceita': False, 'pos_aceita': False}
CARTEIRAS = (('MPESA', 'mpesa', ('84', '85'), 'M-Pesa'), ('EMOLA', 'emola', ('86', '87', '88'), 'e-Mola'))
MAX_BANCOS = 10


def _telemovel(valor, prefixos, nome):
    digitos = re.sub(r'[\s\-()+]', '', str(valor or ''))
    if not digitos:
        return ''
    if len(digitos) == 12 and digitos.startswith('258'):
        digitos = digitos[3:]
    if not (digitos.isdigit() and len(digitos) == 9 and digitos[:2] in prefixos):
        raise serializers.ValidationError(f'O número {nome} tem 9 dígitos e começa por {", ".join(prefixos[:-1])} ou {prefixos[-1]}.')
    return digitos


class BancoSerializer(serializers.Serializer):
    banco = serializers.CharField(max_length=80)
    conta = serializers.CharField(max_length=40, required=False, allow_blank=True, default='')
    nib = serializers.CharField(max_length=30, required=False, allow_blank=True, default='')
    titular = serializers.CharField(max_length=150)

    def validate_conta(self, v):
        v = v.replace(' ', '')
        if v and not v.isdigit():
            raise serializers.ValidationError('O número da conta só tem algarismos.')
        return v

    def validate_nib(self, v):
        v = v.replace(' ', '')
        if v and not (v.isdigit() and len(v) == 21):
            raise serializers.ValidationError('O NIB tem 21 dígitos.')
        return v

    def validate(self, attrs):
        if not attrs.get('conta') and not attrs.get('nib'):
            raise serializers.ValidationError('Indique o número da conta ou o NIB.')
        return attrs


class ContasPagamentoSerializer(serializers.Serializer):
    numerario_aceita = serializers.BooleanField(required=False, default=False)
    numerario_local = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    pos_aceita = serializers.BooleanField(required=False, default=False)
    mpesa_numero = serializers.CharField(required=False, allow_blank=True, default='')
    mpesa_titular = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    emola_numero = serializers.CharField(required=False, allow_blank=True, default='')
    emola_titular = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    bancos = BancoSerializer(many=True, required=False, default=list)

    def validate_mpesa_numero(self, v):
        return _telemovel(v, ('84', '85'), 'M-Pesa')

    def validate_emola_numero(self, v):
        return _telemovel(v, ('86', '87', '88'), 'e-Mola')

    def validate_bancos(self, v):
        if len(v) > MAX_BANCOS:
            raise serializers.ValidationError(f'No máximo {MAX_BANCOS} contas bancárias.')
        return [dict(b) for b in v]

    def validate(self, attrs):
        for _, chave, _, nome in CARTEIRAS:
            if attrs.get(f'{chave}_numero') and not attrs.get(f'{chave}_titular'):
                raise serializers.ValidationError({f'{chave}_titular': f'Indique o titular da conta {nome}.'})
            if not attrs.get(f'{chave}_numero'):
                attrs[f'{chave}_titular'] = ''
        if not attrs.get('numerario_aceita'):
            attrs['numerario_local'] = ''
        return attrs


def contas_da_escola(escola):
    """O que a escola cadastrou (tudo vazio enquanto não cadastrar nada)."""
    registo = ContasPagamentoEscola.objects.filter(escola=escola).first() if escola else None
    return {c: getattr(registo, c) if registo else VAZIO.get(c, '') for c in CAMPOS}


def carteiras_da_escola(contas):
    return [codigo for codigo, chave, _, _ in CARTEIRAS if contas.get(f'{chave}_numero')]


def formas_da_escola(contas):
    """Códigos das formas de pagamento que a escola configurou."""
    tem = (('MPESA', contas.get('mpesa_numero')), ('EMOLA', contas.get('emola_numero')), ('POS', contas.get('pos_aceita')),
           ('TRANSFERENCIA', contas.get('bancos')), ('NUMERARIO', contas.get('numerario_aceita')))
    return [codigo for codigo, valor in tem if valor]


def recusa_forma(escola, codigo):
    """Mensagem de recusa quando a forma escolhida não está configurada pela escola; None se pode seguir."""
    formas = formas_da_escola(contas_da_escola(escola))
    if not formas:
        return 'Cadastre primeiro as formas de pagamento em Finanças → Contas de Pagamento.'
    if codigo not in formas:
        return 'Essa forma de pagamento não está configurada em Finanças → Contas de Pagamento.'
    return None
