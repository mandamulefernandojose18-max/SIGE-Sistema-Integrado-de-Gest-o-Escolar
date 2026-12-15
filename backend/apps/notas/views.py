from apps.lixeira.services import LixeiraDestroyMixin
from rest_framework.decorators import action
from rest_framework import permissions
from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from datetime import timedelta
from django.utils import timezone

from .models import Nota, PermissaoEdicaoNotas
from .serializers import NotaSerializer, SalvarNotasBulkSerializer, PermissaoEdicaoNotasSerializer
from .prazos_service import verificar_prazo_lancamento_trimestre, obter_configuracao_prazos
from apps.turmas.models import Turma
from apps.disciplinas.models import Disciplina
from apps.alunos.models import Aluno
from apps.professores.models import Professor, AlocacaoDocente
from common.utils.avaliacoes_mocambique import calcular_media_trimestral
from common.permissions.rbac import IsEscolaAdmin
from common.permissions.perfis import EQUIPA, PEDAGOGICA, SECRETARIA, DireccaoOuPedagogica, PorPerfil, so_do_professor
from django.db.models import Q
from common.utils.tenant import get_tenant_escola

_CAMPOS_AUDITADOS_NOTA = (
    'teste1', 'teste2', 'teste3', 'teste4', 'trabalho', 'avaliacao_trimestral',
    'media_final', 'resultado', 'comportamento', 'faltas',
)


def _instantaneo_nota(nota):
    """Valores auditáveis de uma nota (None se ainda não existe)."""
    if nota is None:
        return None
    return {c: (str(getattr(nota, c)) if getattr(nota, c) is not None else None) for c in _CAMPOS_AUDITADOS_NOTA}


def _ip_do_pedido(request):
    return request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR') or '127.0.0.1'


def _auditar_nota(request, escola, aluno, disciplina, periodo, antes, nota):
    """Regista criação/alteração de nota com valores antes/depois; ignora gravações sem mudança."""
    depois = _instantaneo_nota(nota)
    if antes == depois:
        return
    from apps.accounts.audit import registrar_auditoria
    registrar_auditoria(
        request.user, escola, 'NOTA', 'CRIACAO' if antes is None else 'ALTERACAO', nota.id,
        f'Nota de {aluno.nome} a {disciplina.nome} ({periodo}) '
        f'{"lançada" if antes is None else "alterada"} por {getattr(request.user, "nome", "") or request.user.email}',
        antes=antes, depois=depois, ip=_ip_do_pedido(request),
    )


class NotaViewSet(viewsets.ModelViewSet):
    serializer_class = NotaSerializer
    permission_classes = [IsAuthenticated]

    # O lançamento e a correcção de notas fazem-se só por POST (valida professor alocado e prazos
    # e é auditado). PUT/PATCH/DELETE genéricos contornariam essas regras.
    def update(self, request, *args, **kwargs):
        return Response({'success': False, 'message': 'Use o lançamento de avaliações (POST).'},
                        status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        return Response({'success': False, 'message': 'A eliminação de notas não é permitida.'},
                        status=status.HTTP_405_METHOD_NOT_ALLOWED)

    @so_do_professor('turma_id')
    def get_queryset(self):
        escola = get_tenant_escola(self.request)
        if not escola:
            return Nota.objects.none()
        qs = Nota.objects.filter(escola=escola)

        turma_id = self.request.query_params.get('turma_id')
        if turma_id:
            qs = qs.filter(turma_id=turma_id)

        disciplina_id = self.request.query_params.get('disciplina_id')
        if disciplina_id:
            qs = qs.filter(disciplina_id=disciplina_id)

        periodo = self.request.query_params.get('periodo')
        if periodo:
            qs = qs.filter(periodo=periodo)

        aluno_id = self.request.query_params.get('aluno_id')
        if aluno_id:
            qs = qs.filter(aluno_id=aluno_id)

        ano_param = self.request.query_params.get('ano_letivo') or self.request.query_params.get('ano')
        if ano_param and str(ano_param).upper() != 'TODOS':
            qs = qs.filter(turma__ano_letivo=ano_param)

        return qs.select_related('aluno', 'disciplina', 'turma').order_by('aluno__nome')

    def create(self, request, *args, **kwargs):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)

        # Regra Oficial MEC: O professor é o único avaliador; apenas docentes podem lançar notas
        if getattr(request.user, 'role', None) not in ['PROFESSOR', 'SUPERADMIN'] and not request.user.is_superuser:
            return Response({
                'success': False,
                'message': 'Apenas professores alocados têm permissão para lançar avaliações.'
            }, status=status.HTTP_403_FORBIDDEN)

        # Lançamento em lote ou individual
        if 'notas' in request.data:
            serializer = SalvarNotasBulkSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data

            turma = get_object_or_404(Turma, id=data['turma_id'], escola=escola)
            disciplina = get_object_or_404(Disciplina, id=data['disciplina_id'], escola=escola)
            periodo = data['periodo']

            # Regra Oficial: Apenas o professor atribuido a turma e disciplina pode lancar notas
            if getattr(request.user, 'role', None) == 'PROFESSOR':
                prof_id = getattr(request.user, 'professor_id', None)
                if not prof_id or not AlocacaoDocente.objects.filter(professor_id=prof_id, turma=turma, disciplina=disciplina).exists():
                    return Response({
                        'success': False,
                        'message': 'Apenas o professor atribuido a esta turma e disciplina pode lancar as notas.'
                    }, status=status.HTTP_403_FORBIDDEN)

            # Validação oficial de Prazos de Calendarização
            permitido, motivo, msg_prazo, _ = verificar_prazo_lancamento_trimestre(
                escola=escola,
                periodo=periodo,
                turma=turma,
                disciplina=disciplina,
                user=request.user
            )
            if not permitido:
                return Response({
                    'success': False,
                    'message': msg_prazo,
                    'bloqueado': True,
                    'motivo': motivo
                }, status=status.HTTP_403_FORBIDDEN)

            salvos = 0
            for item in data['notas']:
                aluno_id = item.get('aluno_id')
                if not aluno_id:
                    continue

                aluno = Aluno.objects.filter(id=aluno_id, escola=escola).first()
                if not aluno:
                    continue

                # Cálculo oficial de avaliação de Moçambique
                calc = calcular_media_trimestral(item)

                nota_antes = Nota.objects.filter(
                    escola=escola, aluno=aluno, disciplina=disciplina, turma=turma, periodo=periodo).first()
                antes_snap = _instantaneo_nota(nota_antes)
                nota_gravada, _ = Nota.objects.update_or_create(
                    escola=escola,
                    aluno=aluno,
                    disciplina=disciplina,
                    turma=turma,
                    periodo=periodo,
                    defaults={
                        'teste1': item.get('teste1') if item.get('teste1') != '' else 0,
                        'teste2': item.get('teste2') if item.get('teste2') != '' else 0,
                        'teste3': item.get('teste3') if item.get('teste3') != '' else None,
                        'teste4': item.get('teste4') if item.get('teste4') != '' else None,
                        'trabalho': item.get('trabalho') if item.get('trabalho') != '' else 0,
                        'avaliacao_trimestral': item.get('avaliacao_trimestral') if item.get('avaliacao_trimestral') != '' else 0,
                        'media_final': calc['mediaFinal'],
                        'resultado': calc['resultado'],
                        'comportamento': item.get('comportamento') or calc.get('comportamento') or '',
                        'anotacao': item.get('anotacao') or None,
                        'faltas': int(item.get('faltas') or 0),
                    }
                )
                nota_gravada.refresh_from_db()
                _auditar_nota(request, escola, aluno, disciplina, periodo, antes_snap, nota_gravada)
                salvos += 1

            return Response({
                'success': True,
                'message': f"Lançamento concluído com sucesso para {salvos} aluno(s).",
                'totalSalvos': salvos
            }, status=status.HTTP_200_OK)

        # Lançamento individual (modal caderneta)
        def _to_uuid(val):
            if not val:
                return None
            import uuid
            if isinstance(val, uuid.UUID):
                return val
            if isinstance(val, dict):
                inner = (
                    val.get('id') or val.get('uuid') or val.get('pk') or
                    val.get('aluno_id') or val.get('turma_id') or val.get('disciplina_id') or val.get('alocacao_id')
                )
                return _to_uuid(inner)
            s = str(val).strip()
            if s.lower() in ('undefined', 'null', '', 'none', '[object object]'):
                return None
            try:
                return uuid.UUID(s)
            except (ValueError, TypeError, AttributeError):
                import re
                m = re.search(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}', s)
                if m:
                    try:
                        return uuid.UUID(m.group(0))
                    except Exception:
                        pass
                return None

        alocacao_uuid = _to_uuid(request.data.get('alocacao_id') or request.data.get('alocacao'))
        aluno_raw = request.data.get('aluno_id') or request.data.get('aluno')
        turma_raw = request.data.get('turma_id') or request.data.get('turma')
        disciplina_raw = request.data.get('disciplina_id') or request.data.get('disciplina')
        periodo = request.data.get('periodo')

        if periodo in ('TODOS', '', None) or periodo not in ('1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE', 'ANUAL'):
            return Response({
                'success': False,
                'message': 'Selecione um trimestre válido (1º, 2º ou 3º Trimestre) para gravar a avaliação.'
            }, status=status.HTTP_400_BAD_REQUEST)

        aluno_uuid = _to_uuid(aluno_raw)
        turma_uuid = _to_uuid(turma_raw)
        disciplina_uuid = _to_uuid(disciplina_raw)

        try:
            escola = get_tenant_escola(request)
            if not escola:
                return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)

            aloc = None
            if alocacao_uuid:
                aloc = AlocacaoDocente.objects.filter(id=alocacao_uuid, escola=escola).select_related('turma', 'disciplina').first()

            aluno = None
            if aluno_uuid:
                aluno = Aluno.objects.filter(id=aluno_uuid, escola=escola).first()

            turma = None
            if turma_uuid:
                turma = Turma.objects.filter(id=turma_uuid, escola=escola).first()
            if not turma and aloc and aloc.turma:
                turma = aloc.turma
            if not turma and aluno and aluno.turma:
                turma = aluno.turma

            disciplina = None
            if disciplina_uuid:
                disciplina = Disciplina.objects.filter(id=disciplina_uuid, escola=escola).first()
            if not disciplina and aloc and aloc.disciplina:
                disciplina = aloc.disciplina

            if not aluno:
                return Response({'success': False, 'message': 'Aluno não encontrado para esta instituição.'}, status=status.HTTP_400_BAD_REQUEST)
            if not turma:
                return Response({'success': False, 'message': 'Turma do aluno não encontrada.'}, status=status.HTTP_400_BAD_REQUEST)
            if not disciplina:
                return Response({'success': False, 'message': 'Disciplina não encontrada para este lançamento.'}, status=status.HTTP_400_BAD_REQUEST)

            # Regra Oficial: Apenas o professor atribuido a turma e disciplina pode lancar notas
            if getattr(request.user, 'role', None) == 'PROFESSOR':
                prof_id = getattr(request.user, 'professor_id', None)
                if not prof_id or not AlocacaoDocente.objects.filter(professor_id=prof_id, turma=turma, disciplina=disciplina).exists():
                    return Response({
                        'success': False,
                        'message': 'Apenas o professor atribuido a esta turma e disciplina pode lancar as notas.'
                    }, status=status.HTTP_403_FORBIDDEN)

            # Validação oficial de Prazos de Calendarização
            permitido, motivo, msg_prazo, _ = verificar_prazo_lancamento_trimestre(
                escola=escola,
                periodo=periodo,
                turma=turma,
                disciplina=disciplina,
                user=request.user
            )
            if not permitido:
                return Response({
                    'success': False,
                    'message': msg_prazo,
                    'bloqueado': True,
                    'motivo': motivo
                }, status=status.HTTP_403_FORBIDDEN)

            calc = calcular_media_trimestral(request.data)

            def parse_num(val):
                if val is None or val == '':
                    return None
                try:
                    return float(str(val).replace(',', '.'))
                except (ValueError, TypeError):
                    return None

            antes_snap = _instantaneo_nota(Nota.objects.filter(
                escola=escola, aluno=aluno, disciplina=disciplina, turma=turma, periodo=periodo).first())
            try:
                nota_obj, created = Nota.objects.update_or_create(
                    escola=escola,
                    aluno=aluno,
                    disciplina=disciplina,
                    turma=turma,
                    periodo=periodo,
                    defaults={
                        'teste1': parse_num(request.data.get('teste1')),
                        'teste2': parse_num(request.data.get('teste2')),
                        'teste3': parse_num(request.data.get('teste3')),
                        'teste4': parse_num(request.data.get('teste4')),
                        'trabalho': parse_num(request.data.get('trabalho')),
                        'avaliacao_trimestral': parse_num(request.data.get('avaliacao_trimestral')),
                        'media_final': calc['mediaFinal'],
                        'resultado': calc['resultado'],
                        'comportamento': request.data.get('comportamento') or calc.get('comportamento') or '',
                        'anotacao': request.data.get('anotacao') or None,
                        'faltas': int(request.data.get('faltas') or 0),
                    }
                )
            except Exception as e:
                return Response({
                    'success': False,
                    'message': f'Erro de integridade ao gravar avaliação: {str(e)}'
                }, status=status.HTTP_400_BAD_REQUEST)

            nota_obj.refresh_from_db()
            _auditar_nota(request, escola, aluno, disciplina, periodo, antes_snap, nota_obj)
            return Response({
                'success': True,
                'message': 'Avaliação gravada com sucesso.',
                'data': NotaSerializer(nota_obj).data
            }, status=status.HTTP_200_OK if not created else status.HTTP_201_CREATED)
        except Exception as err:
            return Response({
                'success': False,
                'message': f'Erro ao processar avaliação: {str(err)}'
            }, status=status.HTTP_400_BAD_REQUEST)

class PrazosTrimestresView(APIView):
    permission_classes = [IsAuthenticated, DireccaoOuPedagogica]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        trimestre_ativo = escola.trimestre_ativo if escola else '1_TRIMESTRE'
        cfg = obter_configuracao_prazos(escola)

        # Avaliar status de cada trimestre para resposta rica
        status_t1, motivo_t1, msg_t1, info_t1 = verificar_prazo_lancamento_trimestre(escola, '1_TRIMESTRE', user=request.user)
        status_t2, motivo_t2, msg_t2, info_t2 = verificar_prazo_lancamento_trimestre(escola, '2_TRIMESTRE', user=request.user)
        status_t3, motivo_t3, msg_t3, info_t3 = verificar_prazo_lancamento_trimestre(escola, '3_TRIMESTRE', user=request.user)

        data_dict = {
            'modo_calendarizacao': getattr(escola, 'modo_calendarizacao', 'MANUAL'),
            'tipo_duracao_automatica': getattr(escola, 'tipo_duracao_automatica', 'SEMANAS'),
            'valor_duracao_automatica': getattr(escola, 'valor_duracao_automatica', 4),
            'data_base_automatica': str(getattr(escola, 'data_base_automatica', '')) if getattr(escola, 'data_base_automatica', None) else '',
            'data_inicio_t1': str(cfg['1_TRIMESTRE']['inicio'] or '') if cfg['1_TRIMESTRE']['inicio'] else '',
            'data_fim_t1': str(cfg['1_TRIMESTRE']['fim'] or '') if cfg['1_TRIMESTRE']['fim'] else '',
            'data_inicio_t2': str(cfg['2_TRIMESTRE']['inicio'] or '') if cfg['2_TRIMESTRE']['inicio'] else '',
            'data_fim_t2': str(cfg['2_TRIMESTRE']['fim'] or '') if cfg['2_TRIMESTRE']['fim'] else '',
            'data_inicio_t3': str(cfg['3_TRIMESTRE']['inicio'] or '') if cfg['3_TRIMESTRE']['inicio'] else '',
            'data_fim_t3': str(cfg['3_TRIMESTRE']['fim'] or '') if cfg['3_TRIMESTRE']['fim'] else '',
            'permitir_sempre_t1': getattr(escola, 'permitir_sempre_t1', False),
            'permitir_sempre_t2': getattr(escola, 'permitir_sempre_t2', False),
            'permitir_sempre_t3': getattr(escola, 'permitir_sempre_t3', False),
        }

        return Response({
            'success': True,
            'trimestreAtivo': trimestre_ativo,
            'modoCalendarizacao': getattr(escola, 'modo_calendarizacao', 'MANUAL'),
            'data': data_dict,
            'prazos': {
                '1_TRIMESTRE': {
                    'aberto': status_t1,
                    'motivo': motivo_t1,
                    'mensagem': msg_t1,
                    'nome': '1º Trimestre',
                    'inicio': data_dict['data_inicio_t1'],
                    'fim': data_dict['data_fim_t1'],
                    'sempre': cfg['1_TRIMESTRE']['sempre'],
                },
                '2_TRIMESTRE': {
                    'aberto': status_t2,
                    'motivo': motivo_t2,
                    'mensagem': msg_t2,
                    'nome': '2º Trimestre',
                    'inicio': data_dict['data_inicio_t2'],
                    'fim': data_dict['data_fim_t2'],
                    'sempre': cfg['2_TRIMESTRE']['sempre'],
                },
                '3_TRIMESTRE': {
                    'aberto': status_t3,
                    'motivo': motivo_t3,
                    'mensagem': msg_t3,
                    'nome': '3º Trimestre',
                    'inicio': data_dict['data_inicio_t3'],
                    'fim': data_dict['data_fim_t3'],
                    'sempre': cfg['3_TRIMESTRE']['sempre'],
                },
            }
        })

    def post(self, request):
        return self._salvar_prazos(request)

    def put(self, request):
        return self._salvar_prazos(request)

    def _salvar_prazos(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)

        d = request.data
        modo = d.get('modo_calendarizacao') or d.get('modo') or 'MANUAL'
        if modo in ('MANUAL', 'AUTOMATICO', 'SEMPRE'):
            escola.modo_calendarizacao = modo

        if 'tipo_duracao_automatica' in d:
            escola.tipo_duracao_automatica = d.get('tipo_duracao_automatica') or 'SEMANAS'
        if 'valor_duracao_automatica' in d and d.get('valor_duracao_automatica') is not None:
            try:
                escola.valor_duracao_automatica = max(1, int(d.get('valor_duracao_automatica')))
            except (ValueError, TypeError):
                pass

        def parse_date(v):
            if not v:
                return None
            try:
                from datetime import datetime
                return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
            except Exception:
                return None

        if 'data_base_automatica' in d:
            escola.data_base_automatica = parse_date(d.get('data_base_automatica'))

        if 'permitir_sempre_t1' in d:
            escola.permitir_sempre_t1 = bool(d.get('permitir_sempre_t1'))
        if 'permitir_sempre_t2' in d:
            escola.permitir_sempre_t2 = bool(d.get('permitir_sempre_t2'))
        if 'permitir_sempre_t3' in d:
            escola.permitir_sempre_t3 = bool(d.get('permitir_sempre_t3'))

        # Se for modo MANUAL ou datas explicitamente fornecidas
        if modo == 'MANUAL' or 'data_inicio_t1' in d:
            escola.data_inicio_t1 = parse_date(d.get('data_inicio_t1'))
            escola.data_fim_t1 = parse_date(d.get('data_fim_t1'))
            escola.data_inicio_t2 = parse_date(d.get('data_inicio_t2'))
            escola.data_fim_t2 = parse_date(d.get('data_fim_t2'))
            escola.data_inicio_t3 = parse_date(d.get('data_inicio_t3'))
            escola.data_fim_t3 = parse_date(d.get('data_fim_t3'))
        elif modo == 'AUTOMATICO':
            # Se for automático, sincronizar datas calculadas na escola
            escola.save()
            cfg = obter_configuracao_prazos(escola)
            escola.data_inicio_t1 = cfg['1_TRIMESTRE']['inicio']
            escola.data_fim_t1 = cfg['1_TRIMESTRE']['fim']
            escola.data_inicio_t2 = cfg['2_TRIMESTRE']['inicio']
            escola.data_fim_t2 = cfg['2_TRIMESTRE']['fim']
            escola.data_inicio_t3 = cfg['3_TRIMESTRE']['inicio']
            escola.data_fim_t3 = cfg['3_TRIMESTRE']['fim']

        escola.save()

        cfg_final = obter_configuracao_prazos(escola)
        return Response({
            'success': True,
            'message': 'Calendário oficial de prazos de lançamento guardado com sucesso!',
            'data': {
                'modo_calendarizacao': escola.modo_calendarizacao,
                'data_inicio_t1': str(escola.data_inicio_t1 or ''),
                'data_fim_t1': str(escola.data_fim_t1 or ''),
                'data_inicio_t2': str(escola.data_inicio_t2 or ''),
                'data_fim_t2': str(escola.data_fim_t2 or ''),
                'data_inicio_t3': str(escola.data_inicio_t3 or ''),
                'data_fim_t3': str(escola.data_fim_t3 or ''),
                'permitir_sempre_t1': escola.permitir_sempre_t1,
                'permitir_sempre_t2': escola.permitir_sempre_t2,
                'permitir_sempre_t3': escola.permitir_sempre_t3,
            }
        }, status=status.HTTP_200_OK)

class AutorizacaoEdicaoView(APIView):
    permission_classes = [IsAuthenticated, IsEscolaAdmin, DireccaoOuPedagogica]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': True, 'data': []})
        perms = PermissaoEdicaoNotas.objects.filter(escola=escola, ativa=True).select_related('turma', 'professor', 'disciplina').order_by('-created_at')
        return Response({'success': True, 'data': PermissaoEdicaoNotasSerializer(perms, many=True).data})

    def post(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        turma = get_object_or_404(Turma, id=request.data.get('turma_id'), escola=escola)

        prof_id = request.data.get('professor_id')
        prof = None
        if prof_id:
            prof = Professor.objects.filter(id=prof_id, escola=escola).first()
            if prof is None:  # id inválido nunca alarga a autorização a todos os professores
                return Response({'success': False, 'message': 'Professor não encontrado nesta escola.'}, status=status.HTTP_400_BAD_REQUEST)

        disc_id = request.data.get('disciplina_id')
        disc = None
        if disc_id:
            disc = Disciplina.objects.filter(id=disc_id, escola=escola).first()
            if disc is None:  # id inválido nunca alarga a autorização a todas as disciplinas
                return Response({'success': False, 'message': 'Disciplina não encontrada nesta escola.'}, status=status.HTTP_400_BAD_REQUEST)

        periodo = request.data.get('periodo', '1_TRIMESTRE')
        horas = int(request.data.get('duracao_horas') or 48)
        expira_em = timezone.now() + timedelta(hours=horas)
        motivo = request.data.get('motivo', 'Autorização Pedagógica de Lançamento')

        perm, _ = PermissaoEdicaoNotas.objects.update_or_create(
            escola=escola,
            turma=turma,
            professor=prof,
            disciplina=disc,
            periodo=periodo,
            defaults={
                'autorizado_por': getattr(request.user, 'nome', 'Direcção / Secretaria'),
                'motivo': motivo,
                'duracao_horas': horas,
                'data_expiracao': expira_em,
                'ativa': True
            }
        )
        registrar_auditoria(
            request.user, escola, 'NOTA', 'DESBLOQUEIO', perm.id,
            f'Desbloqueio de edição de notas ({periodo}, {horas}h) para a turma {turma.nome}. Motivo: {motivo}',
            depois={'periodo': periodo, 'duracao_horas': horas, 'professor_id': str(prof.id) if prof else None,
                    'disciplina_id': str(disc.id) if disc else None, 'turma_id': str(turma.id)},
            ip=_ip_do_pedido(request))
        return Response({
            'success': True,
            'message': 'Autorização de desbloqueio concedida com sucesso!',
            'data': PermissaoEdicaoNotasSerializer(perm).data
        }, status=status.HTTP_201_CREATED)

    def delete(self, request, perm_id=None):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        target_id = perm_id or request.data.get('id') or request.query_params.get('id')
        perm = get_object_or_404(PermissaoEdicaoNotas, id=target_id, escola=escola)
        perm.ativa = False
        perm.save()
        registrar_auditoria(request.user, escola, 'NOTA', 'REVOGACAO', perm.id,
                            'Desbloqueio de edição de notas revogado', ip=_ip_do_pedido(request))
        return Response({'success': True, 'message': 'Autorização de desbloqueio revogada com sucesso.'})


from .models import PlanoAulaSumario, OcorrenciaDisciplinar
from .serializers import PlanoAulaSumarioSerializer, OcorrenciaDisciplinarSerializer
from apps.accounts.audit import registrar_auditoria

class PlanoAulaSumarioViewSet(LixeiraDestroyMixin, viewsets.ModelViewSet):
    queryset = PlanoAulaSumario.objects.all()
    serializer_class = PlanoAulaSumarioSerializer
    permission_classes = [permissions.IsAuthenticated, PorPerfil]
    perfis_escrita = frozenset({'PROFESSOR'})
    perfis_por_accao = {'validar': EQUIPA}
    perfis_leitura = PEDAGOGICA | {'PROFESSOR'}
    campo_dono = 'professor_id'

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, 'role', '')
        escola = get_tenant_escola(self.request)
        qs = PlanoAulaSumario.objects.all()
        if escola:
            qs = qs.filter(escola=escola)
        elif role != 'SUPERADMIN' and user.escola:
            qs = qs.filter(escola=user.escola)
        elif role != 'SUPERADMIN':
            return PlanoAulaSumario.objects.none()

        turma_id = self.request.query_params.get('turma_id')
        if turma_id:
            qs = qs.filter(turma_id=turma_id)
        disciplina_id = self.request.query_params.get('disciplina_id')
        if disciplina_id:
            qs = qs.filter(disciplina_id=disciplina_id)
        professor_id = self.request.query_params.get('professor_id')
        if role == 'PROFESSOR':
            # O professor nunca escolhe de quem são os sumários: ignora ?professor_id= e vê só os seus.
            qs = qs.filter(professor_id=getattr(user, 'professor_id', None))
        elif professor_id:
            qs = qs.filter(professor_id=professor_id)

        return qs.select_related('turma', 'disciplina', 'professor').order_by('-data', 'numero_aula')

    def perform_create(self, serializer):
        escola = get_tenant_escola(self.request) or getattr(self.request.user, 'escola', None)
        prof = serializer.validated_data.get('professor')
        if getattr(self.request.user, 'role', '') == 'PROFESSOR':  # o professor só regista em nome próprio
            from apps.professores.models import Professor
            prof = Professor.objects.filter(id=self.request.user.professor_id, escola=escola).first()
        obj = serializer.save(escola=escola, professor=prof)
        registrar_auditoria(self.request.user, escola, 'SUMARIO', 'CRIACAO', obj.id, f'Sumário de aula #{obj.numero_aula} ({obj.tema})')

    @action(detail=True, methods=['post'], url_path='validar')
    def validar(self, request, pk=None):
        role = getattr(request.user, 'role', '')
        if role not in ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP'] and not getattr(request.user, 'is_superuser', False):
            return Response({'success': False, 'message': 'Competência exclusiva do Director Pedagógico (DAP) ou Direcção.'}, status=403)
        obj = self.get_object()
        acao_val = request.data.get('status', 'VALIDADO_DAP')
        obj.status_validacao = acao_val
        obj.observacoes_dap = request.data.get('observacoes_dap', '')
        obj.validado_por = request.user
        obj.data_validacao = timezone.now()
        obj.save()
        registrar_auditoria(request.user, obj.escola, 'SUMARIO', 'VALIDACAO', obj.id, f'Validação de sumário #{obj.numero_aula} pelo DAP')
        return Response({'success': True, 'message': 'Sumário validado pedagogicamente com sucesso!', 'data': self.get_serializer(obj).data})

class OcorrenciaDisciplinarViewSet(LixeiraDestroyMixin, viewsets.ModelViewSet):
    queryset = OcorrenciaDisciplinar.objects.all()
    serializer_class = OcorrenciaDisciplinarSerializer
    permission_classes = [permissions.IsAuthenticated, PorPerfil]
    perfis_escrita = frozenset({'PROFESSOR'})
    perfis_por_accao = {'homologar': EQUIPA}
    perfis_leitura = PEDAGOGICA | SECRETARIA | {'PROFESSOR'}
    campo_dono = 'autor_id'

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, 'role', '')
        escola = get_tenant_escola(self.request)
        qs = OcorrenciaDisciplinar.objects.all()
        if escola:
            qs = qs.filter(escola=escola)
        elif role != 'SUPERADMIN' and user.escola:
            qs = qs.filter(escola=user.escola)
        elif role != 'SUPERADMIN':
            return OcorrenciaDisciplinar.objects.none()

        if role == 'PROFESSOR':
            # O professor vê as ocorrências que registou e as das turmas onde lecciona.
            from common.permissions.perfis import turmas_do_professor
            qs = qs.filter(Q(autor_id=user.id) | Q(turma_id__in=turmas_do_professor(user)))

        aluno_id = self.request.query_params.get('aluno_id')
        if aluno_id:
            qs = qs.filter(aluno_id=aluno_id)
        turma_id = self.request.query_params.get('turma_id')
        if turma_id:
            qs = qs.filter(turma_id=turma_id)
        gravidade = self.request.query_params.get('gravidade')
        if gravidade:
            qs = qs.filter(gravidade=gravidade)
        return qs.select_related('aluno', 'turma', 'autor').order_by('-data', '-created_at')

    def perform_create(self, serializer):
        escola = get_tenant_escola(self.request) or getattr(self.request.user, 'escola', None)
        obj = serializer.save(escola=escola, autor=self.request.user)
        registrar_auditoria(self.request.user, escola, 'DISCIPLINA', 'CRIACAO', obj.id, f'Registo de ocorrência {obj.gravidade} para aluno {obj.aluno.nome_completo}')

    @action(detail=True, methods=['post'], url_path='homologar')
    def homologar(self, request, pk=None):
        role = getattr(request.user, 'role', '')
        if role not in ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP'] and not getattr(request.user, 'is_superuser', False):
            return Response({'success': False, 'message': 'Competência do DAP ou Direcção da Escola.'}, status=403)
        obj = self.get_object()
        obj.status_validacao = 'HOMOLOGADA_DAP'
        obj.parecer_dap = request.data.get('parecer_dap', obj.parecer_dap)
        obj.validado_por = request.user
        obj.save()
        registrar_auditoria(request.user, obj.escola, 'DISCIPLINA', 'HOMOLOGACAO', obj.id, f'Homologação de ocorrência disciplinar pelo DAP')
        return Response({'success': True, 'message': 'Ocorrência homologada com sucesso!', 'data': self.get_serializer(obj).data})
