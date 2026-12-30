"""Plano de Alunos e Turmas (/api/v1/percurso/plano-alunos/): só a Direcção da escola."""
from django.http import HttpResponse
from rest_framework.exceptions import ValidationError

from apps.accounts.audit import registrar_auditoria
from common.permissions.perfis import DIRECCAO

from . import motor, plano_export, plano_motor
from .models import PlanoAlunos
from .views import _Base, _ok


class _Plano(_Base):
    leitura = DIRECCAO
    escrita = DIRECCAO

    def ano_base(self, request, escola):
        valor = str((request.query_params if request.method == 'GET' else request.data).get('ano') or '').strip()
        if not valor:
            return motor.ano_activo(escola)[:4]
        if len(valor) != 4 or not valor.isdigit():
            raise ValidationError({'ano': 'Ano lectivo inválido.'})
        return valor

    def guardado(self, escola, ano_base):
        return PlanoAlunos.objects.filter(escola=escola, ano_destino=str(int(ano_base) + 1)).first()


def _estado(p):
    if not p:
        return {'estado': '', 'estado_nome': 'Por guardar', 'actualizado_em': '', 'por': ''}
    quem = p.aprovado_por if p.estado == 'APROVADO' else p.criado_por
    return {'estado': p.estado, 'estado_nome': p.get_estado_display(),
            'actualizado_em': p.updated_at.strftime('%d/%m/%Y'), 'por': quem}


def _previsto_e_real(escola, ano):
    """Quando o ano planeado chega: o que o plano aprovado (ou guardado) previa contra o que há."""
    p = PlanoAlunos.objects.filter(escola=escola, ano_destino=ano).first()
    if not p:
        return []
    real = {c['classe']: c['actual'] for c in plano_motor.prever(escola, ano)['classes']}
    previsto = {c['classe']: c['total'] for c in p.resultado.get('classes', [])}
    return [{'classe': c, 'previsto': previsto.get(c, 0), 'real': real.get(c, 0), 'diferenca': real.get(c, 0) - previsto.get(c, 0)}
            for c in sorted(set(real) | set(previsto), key=lambda x: (plano_motor.config.ordem_classe(x), x))]


class PlanoAlunosView(_Plano):
    """GET: previsão com os ajustes guardados. PUT: guardar os ajustes (volta a rascunho)."""

    def get(self, request):
        escola = self.escola(request)
        ano = self.ano_base(request, escola)
        p = self.guardado(escola, ano)
        parametros = p.parametros if p else {}
        return _ok({'anos': plano_motor.anos_disponiveis(escola), 'parametros': parametros, 'plano': _estado(p),
                    'previsao': plano_motor.prever(escola, ano, parametros),
                    'comparacao': _previsto_e_real(escola, ano)})

    def put(self, request):
        escola = self.escola(request)
        ano = self.ano_base(request, escola)
        parametros = plano_motor.limpar_parametros(request.data.get('parametros'))
        previsao = plano_motor.prever(escola, ano, parametros)
        if not previsao['classes']:
            raise ValidationError({'detail': f'Não há alunos nem turmas em {ano} para planear.'})
        p, criado = PlanoAlunos.objects.update_or_create(
            escola=escola, ano_destino=previsao['ano_destino'],
            defaults={'ano_base': ano, 'parametros': parametros, 'resultado': previsao, 'estado': 'RASCUNHO',
                      'criado_por': getattr(request.user, 'nome', '') or '', 'aprovado_por': ''})
        registrar_auditoria(usuario=request.user, escola=escola, entidade='PLANO_ALUNOS',
                            acao='CRIADO' if criado else 'ALTERADO', objeto_id=p.id,
                            depois={'ano': p.ano_destino, 'total': previsao['totais']['total'], 'parametros': parametros})
        return _ok({'plano': _estado(p), 'parametros': parametros, 'previsao': previsao})


class PlanoCalcularView(_Plano):
    """POST: experimentar ajustes sem gravar."""

    def post(self, request):
        escola = self.escola(request)
        ano = self.ano_base(request, escola)
        return _ok({'previsao': plano_motor.prever(escola, ano, request.data.get('parametros'))})


class PlanoAprovarView(_Plano):
    def post(self, request):
        escola = self.escola(request)
        p = self.guardado(escola, self.ano_base(request, escola))
        if not p:
            raise ValidationError({'detail': 'Guarde o plano antes de o aprovar.'})
        p.estado, p.aprovado_por = 'APROVADO', getattr(request.user, 'nome', '') or ''
        p.save(update_fields=['estado', 'aprovado_por', 'updated_at'])
        registrar_auditoria(usuario=request.user, escola=escola, entidade='PLANO_ALUNOS', acao='APROVADO',
                            objeto_id=p.id, depois={'ano': p.ano_destino})
        return _ok({'plano': _estado(p)})


class PlanoExportarView(_Plano):
    """GET ?formato=pdf|xlsx: o plano guardado tal como foi gravado; sem plano, a previsão actual."""

    TIPOS = {'pdf': 'application/pdf',
             'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}

    def get(self, request):
        escola = self.escola(request)
        ano = self.ano_base(request, escola)
        formato = str(request.query_params.get('formato') or 'pdf').lower()
        if formato not in self.TIPOS:
            raise ValidationError({'formato': 'Formato inválido.'})
        p = self.guardado(escola, ano)
        dados = p.resultado if p else plano_motor.prever(escola, ano)
        estado = p.get_estado_display() if p else 'Por guardar'
        gerar = plano_export.pdf_plano if formato == 'pdf' else plano_export.xlsx_plano
        resposta = HttpResponse(gerar(escola, dados, estado), content_type=self.TIPOS[formato])
        resposta['Content-Disposition'] = f'attachment; filename="plano_alunos_{dados["ano_destino"]}.{formato}"'
        return resposta
