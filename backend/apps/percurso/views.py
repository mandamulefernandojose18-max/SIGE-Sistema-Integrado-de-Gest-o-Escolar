from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.audit import registrar_auditoria
from apps.alunos.models import Aluno
from apps.turmas.models import Turma
from common.permissions.perfis import DIRECCAO, FINANCAS, PEDAGOGICA, SECRETARIA, pode_ver_aluno
from common.utils.tenant import get_tenant_escola

from . import config, motor
from .models import Matricula, ResultadoDisciplina

SECRETARIADO = DIRECCAO | SECRETARIA


def _ok(dados, codigo=status.HTTP_200_OK):
    return Response({'success': True, 'data': dados}, status=codigo)


class _Base(APIView):
    permission_classes = [IsAuthenticated]
    leitura = SECRETARIADO | PEDAGOGICA
    escrita = SECRETARIADO

    def escola(self, request):
        perfil = getattr(request.user, 'role', '')
        permitidos = self.leitura if request.method == 'GET' else self.escrita
        if not getattr(request.user, 'is_superuser', False) and (perfil in FINANCAS or perfil not in permitidos):
            raise PermissionDenied('O seu perfil não tem permissão para esta operação.')
        escola = get_tenant_escola(request)
        if not escola:
            raise ValidationError({'escola': 'Nenhuma instituição identificada.'})
        return escola

    def aluno(self, escola, aluno_id):
        try:
            return get_object_or_404(Aluno.objects.select_related('turma'), pk=aluno_id, escola=escola)
        except (ValueError, TypeError) as e:
            raise ValidationError({'aluno': str(e)})

    def handle_exception(self, exc):
        if isinstance(exc, motor.Regra):
            return Response({'success': False, 'message': str(exc), 'detail': str(exc)}, status=status.HTTP_409_CONFLICT)
        return super().handle_exception(exc)


class ConfigView(_Base):
    """GET/PUT: ciclo, fecho de ciclo e classe seguinte por classe; regras do certificado."""
    escrita = DIRECCAO | PEDAGOGICA

    def get(self, request):
        escola = self.escola(request)
        return _ok({'classes': [config.config_classe(escola, c) for c in config.nomes_de_classes(escola)],
                    'certificado': config.regras_certificado(escola), 'ano_activo': motor.ano_activo(escola)})

    def put(self, request):
        escola = self.escola(request)
        try:
            anterior = config.guardar(escola, request.data.get('classes'), request.data.get('certificado'))
        except (ValueError, AttributeError) as e:
            raise ValidationError({'detail': str(e)})
        registrar_auditoria(usuario=request.user, escola=escola, entidade='CONFIG_PERCURSO', acao='ALTERADA',
                            objeto_id=escola.id, antes=anterior, depois=escola.config_percurso)
        return self.get(request)


class ResultadoDisciplinaSerializer(serializers.ModelSerializer):
    nota = serializers.IntegerField(min_value=0, max_value=20, required=False, allow_null=True)

    class Meta:
        model = ResultadoDisciplina
        fields = ['id', 'disciplina_nome', 'classe', 'ano_lectivo', 'nota', 'situacao', 'tipo_avaliacao', 'documento',
                  'registado_por', 'anulado', 'motivo_anulacao', 'created_at']
        read_only_fields = ['id', 'registado_por', 'anulado', 'motivo_anulacao', 'created_at']


class RegistosView(_Base):
    """Aprovações que não estão nas cadernetas (anos anteriores, transferência, dispensa). Não se apagam: anulam-se."""

    def get(self, request, aluno_id):
        escola = self.escola(request)
        aluno = self.aluno(escola, aluno_id)
        return _ok(ResultadoDisciplinaSerializer(
            ResultadoDisciplina.objects.filter(escola=escola, aluno=aluno), many=True).data)

    def post(self, request, aluno_id):
        escola = self.escola(request)
        aluno = self.aluno(escola, aluno_id)
        s = ResultadoDisciplinaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        ano = d['ano_lectivo']
        if not (ano.isdigit() and 1975 <= int(ano) <= timezone.localdate().year + 1):
            raise ValidationError({'ano_lectivo': 'Ano lectivo inválido.'})
        if d['situacao'] != 'DISPENSADO' and d.get('nota') is None:
            raise ValidationError({'nota': 'Indique a nota.'})
        classe = next((c for c in config.nomes_de_classes(escola) if config.mesma_classe(c, d['classe'])), d['classe'])
        if ResultadoDisciplina.objects.filter(
                escola=escola, aluno=aluno, anulado=False, ano_lectivo=ano, classe=classe,
                disciplina_nome__iexact=d['disciplina_nome'], tipo_avaliacao=d['tipo_avaliacao']).exists():
            raise ValidationError({'detail': 'Este registo já existe.'})
        r = s.save(escola=escola, aluno=aluno, classe=classe, registado_por=getattr(request.user, 'nome', '') or '')
        registrar_auditoria(usuario=request.user, escola=escola, entidade='RESULTADO_DISCIPLINA', acao='REGISTADO',
                            objeto_id=r.id, depois=dict(ResultadoDisciplinaSerializer(r).data),
                            descricao=f'{r.disciplina_nome} {r.ano_lectivo} de {aluno.nome_completo}')
        return _ok(ResultadoDisciplinaSerializer(r).data, status.HTTP_201_CREATED)


class RegistoAnularView(_Base):
    def post(self, request, pk):
        escola = self.escola(request)
        r = get_object_or_404(ResultadoDisciplina, pk=pk, escola=escola)
        motivo = str(request.data.get('motivo') or '').strip()
        if len(motivo) < 5:
            raise ValidationError({'motivo': 'Indique o motivo da anulação.'})
        r.anulado, r.motivo_anulacao = True, motivo[:255]
        r.save(update_fields=['anulado', 'motivo_anulacao'])
        registrar_auditoria(usuario=request.user, escola=escola, entidade='RESULTADO_DISCIPLINA', acao='ANULADO',
                            objeto_id=r.id, depois={'motivo': motivo[:255]})
        return _ok(ResultadoDisciplinaSerializer(r).data)


class AlunoCodigoView(_Base):
    """Consulta por código permanente: identidade + percurso ano a ano."""

    def get(self, request):
        escola = self.escola(request)
        codigo = str(request.query_params.get('codigo') or '').strip()
        aluno_id = request.query_params.get('aluno')
        if aluno_id:
            aluno = self.aluno(escola, aluno_id)
        elif codigo:
            aluno = (Aluno.objects.filter(escola=escola, matricula__iexact=codigo).select_related('turma').first())
        else:
            raise ValidationError({'codigo': 'Indique o código do aluno.'})
        if not aluno or not pode_ver_aluno(request.user, aluno):
            return Response({'success': False, 'message': 'Aluno não encontrado nesta escola.'},
                            status=status.HTTP_404_NOT_FOUND)
        return _ok(motor.historico(escola, aluno))


class RenovarView(_Base):
    def post(self, request, aluno_id):
        escola = self.escola(request)
        matricula, criada = motor.renovar(escola, self.aluno(escola, aluno_id), request.user)
        return _ok(motor.serializar(matricula), status.HTTP_201_CREATED if criada else status.HTTP_200_OK)


class ResultadoView(_Base):
    def post(self, request, aluno_id):
        escola = self.escola(request)
        resultado = str(request.data.get('resultado') or '').strip().upper()
        return _ok(motor.lancar_resultado(escola, self.aluno(escola, aluno_id), resultado, request.user,
                                          request.data.get('ano_lectivo') or None))


class ColocarView(_Base):
    def post(self, request, pk):
        escola = self.escola(request)
        matricula = get_object_or_404(Matricula.objects.select_related('aluno'), pk=pk, escola=escola)
        turma = Turma.objects.filter(pk=request.data.get('turma_id') or None, escola=escola).first()
        if not turma:
            raise ValidationError({'turma_id': 'Seleccione a turma.'})
        return _ok(motor.serializar(motor.colocar_em_turma(escola, matricula, turma, request.user)))


class PendentesView(_Base):
    def get(self, request):
        escola = self.escola(request)
        linhas = motor.pendentes(escola, request.query_params.get('ano'), request.query_params.get('classe') or '')
        try:
            pagina = max(1, int(request.query_params.get('pagina') or 1))
        except ValueError:
            pagina = 1
        return _ok({'total': len(linhas), 'pagina': pagina, 'paginas': max(1, (len(linhas) + 49) // 50),
                    'linhas': linhas[(pagina - 1) * 50:pagina * 50]})


class VagasView(_Base):
    def get(self, request):
        escola = self.escola(request)
        ano = request.query_params.get('ano') or motor.ano_seguinte(motor.ano_activo(escola))
        return _ok({'ano': ano, 'classes': motor.vagas(escola, ano)})
