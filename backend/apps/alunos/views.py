from apps.pagamentos.contas import carteiras_da_escola, contas_da_escola
from apps.pagamentos.metodos import metodo_oficial
from apps.lixeira.services import enviar_para_lixeira
from apps.lixeira.services import LixeiraDestroyMixin
from rest_framework import permissions
from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from django.db.models import Q, Count
from django.utils import timezone

from .educando import aluno_alvo_id, educandos_ids
from common.permissions.perfis import PEDAGOGICA, SECRETARIA, PorPerfil, so_do_portal, so_do_professor, pode_ver_aluno
from .models import Aluno
from .serializers import AlunoSerializer, TransferirAlunoSerializer
from .views_area import AreaDoAlunoMixin
from apps.turmas.models import Turma
from apps.notas.models import Nota
from apps.pagamentos.models import Pagamento

class AlunoViewSet(AreaDoAlunoMixin, LixeiraDestroyMixin, viewsets.ModelViewSet):
    serializer_class = AlunoSerializer
    permission_classes = [IsAuthenticated, PorPerfil]
    perfis_escrita = SECRETARIA
    perfis_por_accao = {'transferir': SECRETARIA | PEDAGOGICA}

    @so_do_portal(lambda qs, ids: qs.filter(id__in=ids))
    @so_do_professor('turma_id')
    def get_queryset(self):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(self.request)
        if escola:
            qs = Aluno.objects.filter(escola=escola)
        else:
            qs = Aluno.objects.none()

        turma_id = self.request.query_params.get('turma_id') or self.request.query_params.get('turmaId')
        if turma_id:
            qs = qs.filter(turma_id=turma_id)

        # Lista por disciplina (presenças): fora os repetentes que não a frequentam
        disciplina_id = self.request.query_params.get('disciplina_id')
        if disciplina_id and escola and self.action == 'list':
            import uuid
            from apps.disciplinas.models import Disciplina
            from .inscricao import ids_que_nao_cursam
            try:
                disc = Disciplina.objects.filter(id=uuid.UUID(disciplina_id), escola=escola).first()
            except ValueError:
                disc = None
            if disc:
                qs = qs.exclude(id__in=ids_que_nao_cursam(qs, disc))

        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)

        classe_param = self.request.query_params.get('classe')
        if classe_param:
            if classe_param == 'SEM_TURMA':
                qs = qs.filter(turma__isnull=True)
            elif classe_param != 'TODAS':
                qs = qs.filter(Q(classe__iexact=classe_param) | Q(turma__grau_ano__iexact=classe_param))

        ano_param = (
            self.request.query_params.get('ano_ingresso') or 
            self.request.query_params.get('ano') or 
            self.request.query_params.get('ano_letivo')
        )
        if ano_param and str(ano_param).upper() != 'TODOS':
            qs = qs.filter(Q(ano_ingresso=ano_param) | Q(turma__ano_letivo=ano_param))

        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(
                Q(nome__icontains=search) |
                Q(apelido__icontains=search) |
                Q(matricula__icontains=search) |
                Q(numero_documento__icontains=search)
            )

        # turma_nome/turma_grau no serializer: um só JOIN em vez de uma query por aluno
        return qs.select_related('turma').order_by('nome')

    def perform_create(self, serializer):
        from common.utils.tenant import get_tenant_escola
        from rest_framework import serializers as drf_serializers
        escola = get_tenant_escola(self.request)
        if not escola and serializer.validated_data.get('turma'):
            escola = serializer.validated_data['turma'].escola

        if not escola:
            raise drf_serializers.ValidationError({
                'escola': 'Nenhuma escola seleccionada. Por favor, seleccione uma escola no topo antes de matricular o aluno.'
            })

        from apps.tenants.pacotes import mensagem_limite_excedido
        msg_limite = mensagem_limite_excedido(escola, 'alunos')
        if msg_limite:
            raise drf_serializers.ValidationError({'limite': msg_limite})

        turma = serializer.validated_data.get('turma')
        if turma and turma.escola_id != escola.id:
            raise drf_serializers.ValidationError({
                'turma': 'A turma selecionada pertence a uma instituição de ensino diferente da escola ativa.'
            })

        ano_ingresso = (
            serializer.validated_data.get('ano_ingresso') or 
            self.request.data.get('ano_ingresso') or 
            (escola.ano_letivo_ativo if escola else None) or
            str(timezone.localdate().year)
        )

        from .models import gerar_proxima_matricula
        turma = serializer.validated_data.get('turma')
        classe = serializer.validated_data.get('classe') or (turma.grau_ano if turma else None)
        area = serializer.validated_data.get('area') or (turma.area if turma else None)
        matricula = gerar_proxima_matricula(
            escola=escola,
            ano_ingresso=ano_ingresso,
            classe=classe,
            turma=turma,
            area=area,
        )
        serializer.save(escola=escola, matricula=matricula, ano_ingresso=ano_ingresso)

    def list(self, request, *args, **kwargs):
        # Suporte a paginação e resposta compatível
        page = self.paginate_queryset(self.get_queryset())
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(self.get_queryset(), many=True)
        return Response({'success': True, 'data': serializer.data})

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return Response({'success': True, 'data': serializer.data})

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response({'success': True, 'data': serializer.data}, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        response = super().update(request, *args, **kwargs)
        return Response({'success': True, 'data': response.data})

    def destroy(self, request, *args, **kwargs):
        super().destroy(request, *args, **kwargs)
        return Response({'success': True, 'message': 'Aluno excluído com sucesso.'})

    @action(detail=True, methods=['get'], url_path='foto')
    def foto(self, request, pk=None):
        return Response({'success': True, 'data': {'foto_base64': self.get_object().foto_base64}})

    @action(detail=False, methods=['get'], url_path='disciplinas-inscricao')
    def disciplinas_inscricao(self, request):
        """Disciplinas da Classe/Área para a matrícula, com as que o aluno reprovou em anos terminados (se houver
        registo): pelo aluno indicado ou pelo número do documento de identificação."""
        from common.utils.tenant import get_tenant_escola
        from apps.pautas.services import AREAS_EXAME_1_CICLO
        from .area import faz_todas_as_areas
        from .inscricao import area_do_1_ciclo, chave_materia, disciplinas_do_plano, resultados_anteriores

        if getattr(request.user, 'role', '') not in (SECRETARIA | PEDAGOGICA | {'SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'}):
            return Response({'success': False, 'message': 'Sem permissão.'}, status=status.HTTP_403_FORBIDDEN)
        escola = get_tenant_escola(request)
        classe = (request.query_params.get('classe') or '').strip()
        if not escola or not classe:
            return Response({'success': True, 'data': [], 'historico': False})
        aluno = None
        aluno_id = (request.query_params.get('aluno_id') or '').strip()
        numero = (request.query_params.get('numero_documento') or '').strip()
        if aluno_id:
            import uuid
            try:
                aluno = Aluno.objects.filter(escola=escola, id=uuid.UUID(aluno_id)).first()
            except ValueError:
                aluno = None
        elif numero:
            aluno = Aluno.objects.filter(escola=escola, numero_documento__iexact=numero).order_by('-updated_at').first()
        anteriores = resultados_anteriores(aluno, classe) if aluno else {}
        dados = []
        todas = faz_todas_as_areas(escola, classe)
        # 10.ª–12.ª com categoria: o formulário separa o tronco comum das disciplinas da categoria
        from apps.disciplinas import ciclo2
        par = ciclo2.categoria_de(request.query_params.get('area')) if ciclo2.e_2ciclo(classe) else None
        for d in disciplinas_do_plano(escola, classe, request.query_params.get('area')):
            r = anteriores.get(chave_materia(d.nome, d.codigo))
            dados.append({'id': str(d.id), 'nome': d.nome, 'reprovou': bool(r and r['reprovou']),
                          'media': r['media'] if r else None, 'ano': r['ano'] if r else None,
                          'area_exame': area_do_1_ciclo(d.nome, d.codigo) if todas else None,
                          'grupo': ('tronco' if ciclo2.e_tronco_comum(d) else 'categoria') if par else None})
        areas = [{'sigla': sigla, 'titulo': cfg['titulo'].split(' - ', 1)[-1]} for sigla, cfg in AREAS_EXAME_1_CICLO.items()
                 if any(x['area_exame'] == sigla for x in dados)]
        return Response({'success': True, 'data': dados, 'historico': bool(anteriores), 'areas': areas,
                         'categoria': par[1]['codigo'] if par else None})

    @action(detail=True, methods=['post', 'put'], url_path='transferir')
    def transferir(self, request, pk=None):
        aluno = self.get_object()
        serializer = TransferirAlunoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        turma_destino = Turma.objects.filter(
            id=serializer.validated_data['turma_destino_id'],
            escola=aluno.escola
        ).first()

        if not turma_destino:
            return Response({'success': False, 'message': 'Turma de destino não encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.disciplinas.plano import mesma_classe
        from apps.turmas import formacao
        classe = aluno.classe or getattr(aluno.turma, 'grau_ano', '')
        if classe and not mesma_classe(turma_destino.grau_ano, classe):
            recusa = (f'O aluno é da {classe} e a {turma_destino.nome} é da {turma_destino.grau_ano}: '
                      'a mudança de classe faz-se em Percurso & Matrícula por Ano.')
        else:
            recusa = formacao.recusa_de_lugar(turma_destino, aluno.id)
        if recusa:
            return Response({'success': False, 'message': recusa}, status=status.HTTP_400_BAD_REQUEST)

        formacao.colocar(aluno, turma_destino)

        return Response({
            'success': True,
            'message': f"Aluno {aluno.nome} transferido para {turma_destino.nome} com sucesso!",
            'data': AlunoSerializer(aluno).data
        })

class AlunoStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if escola:
            qs = Aluno.objects.filter(escola=escola)
        elif getattr(request.user, 'role', '') == 'SUPERADMIN':
            qs = Aluno.objects.all()
        else:
            qs = Aluno.objects.none()

        total = qs.count()
        ativos = qs.filter(status='ATIVO').count()
        genero_counts = dict(qs.values_list('genero').annotate(total=Count('id')))
        genero_m = genero_counts.get('M', 0)
        genero_f = genero_counts.get('F', 0)
        genero_dict = {'M': genero_m, 'F': genero_f}

        return Response({
            'success': True,
            'data': {
                'totalAlunos': total,
                'totalGeral': total,
                'alunosAtivos': ativos,
                'taxaRetencao': 0.0,
                'taxaEvasao': 0.0,
                'porGenero': genero_dict,
                'genero': genero_dict
            }
        })


class AlunoPerfilMeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        alvo = aluno_alvo_id(request)
        if not alvo:
            return Response({'success': False, 'message': 'Utilizador não é um aluno cadastrado.'}, status=status.HTTP_404_NOT_FOUND)
        aluno = Aluno.objects.filter(id=alvo).first()
        if not aluno:
            return Response({'success': False, 'message': 'Aluno não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'data': AlunoSerializer(aluno).data})

class AlunoMeNotasView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        role = getattr(request.user, 'role', '')
        target_aluno_id = aluno_alvo_id(request)
        if not target_aluno_id and role not in ('ALUNO', 'ENCARREGADO'):
            # Utilizadores da escola / professores / superadmin consultam notas de um aluno (nunca alunos e encarregados: só os seus)
            target_aluno_id = request.query_params.get('aluno_id') or request.query_params.get('alunoId')
        if not target_aluno_id:
            return Response({'success': False, 'message': 'Não autorizado ou nenhum aluno especificado.'}, status=status.HTTP_403_FORBIDDEN)

        aluno = Aluno.objects.select_related('escola', 'turma').filter(id=target_aluno_id).first()
        # Isolamento entre escolas: só o SuperAdmin consulta alunos de qualquer escola
        if aluno and role != 'SUPERADMIN' and aluno.escola_id != getattr(request.user, 'escola_id', None):
            aluno = None
        if aluno and role not in ('ALUNO', 'ENCARREGADO') and not pode_ver_aluno(request.user, aluno):
            aluno = None  # professor fora das suas turmas e financeiro: o aluno "não existe" para eles
        if not aluno:
            return Response({'success': False, 'message': 'Aluno não encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        escola = aluno.escola
        if escola and hasattr(escola, 'resolver_publicacao_notas'):
            pub_trimestre, permitir_vis, modo_pub, info_periodo = escola.resolver_publicacao_notas()
        else:
            permitir_vis = getattr(escola, 'permitir_visualizacao_notas', True) if escola else True
            pub_trimestre = getattr(escola, 'publicacao_notas_trimestre', 'TODOS') if escola else 'TODOS'
            modo_pub = 'MANUAL'
            info_periodo = None

        # Período selecionado na consulta pelo utilizador:
        periodo_param = request.query_params.get('periodo')
        if not periodo_param or str(periodo_param).upper() in ('TODOS', 'ALL', 'ANUAL', 'GERAL'):
            periodo_solicitado = 'TODOS'
        elif str(periodo_param).upper() in ('1', 'T1', '1_TRIMESTRE', 'I'):
            periodo_solicitado = '1_TRIMESTRE'
        elif str(periodo_param).upper() in ('2', 'T2', '2_TRIMESTRE', 'II', '1_E_2', '1_E_2_TRIMESTRE'):
            periodo_solicitado = '2_TRIMESTRE'
        elif str(periodo_param).upper() in ('3', 'T3', '3_TRIMESTRE', 'III'):
            periodo_solicitado = '3_TRIMESTRE'
        else:
            periodo_solicitado = 'TODOS'

        if not permitir_vis or pub_trimestre == 'NENHUM':
            msg_suspensao = (
                'A visualização de notas está fora do período programado pela Direcção da Escola.'
                if modo_pub == 'DATAS'
                else 'A visualização de notas está temporariamente suspensa pela Direcção da Escola.'
            )
            return Response({
                'success': True,
                'data': {
                    'permitirVisualizacaoNotas': False,
                    'publicacaoNotasTrimestre': 'NENHUM',
                    'modoPublicacaoNotas': modo_pub,
                    'infoPeriodo': info_periodo,
                    'periodoVisualizacao': periodo_solicitado,
                    'mensagem': msg_suspensao,
                    'disciplinas': [],
                    'mediaGeral': None,
                    'situacao': 'Suspenso'
                }
            })

        # Trimestres publicados oficialmente pela escola:
        # 1. I Trimestre -> ['1_TRIMESTRE']
        # 2. I e II Trimestre -> ['1_TRIMESTRE', '2_TRIMESTRE']
        # 4. Todos os Trimestres -> ['1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE']
        if pub_trimestre == '1_TRIMESTRE':
            trimestres_publicados = ['1_TRIMESTRE']
        elif pub_trimestre == '2_TRIMESTRE':
            trimestres_publicados = ['1_TRIMESTRE', '2_TRIMESTRE']
        elif pub_trimestre == '3_TRIMESTRE':
            trimestres_publicados = ['1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE']
        elif pub_trimestre == 'TODOS':
            trimestres_publicados = ['1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE']
        else:
            trimestres_publicados = ['1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE']

        # Ano escolhido no portal: a turma e as notas desse ano
        from apps.documentos.services.ano_documento import ano_pedido, colocar_no_ano
        ano = ano_pedido(request)
        if ano:
            colocar_no_ano(aluno, escola, ano)

        # Disciplinas aplicáveis
        from apps.disciplinas.models import Disciplina
        from apps.pautas.services import obter_disciplinas_pauta_turma

        if aluno.turma:
            disciplinas = list(obter_disciplinas_pauta_turma(aluno.turma))
        else:
            disciplinas = []

        # Se a turma não tiver disciplinas pré-definidas, buscar disciplinas com notas cadastradas
        notas_do_aluno = Nota.objects.filter(aluno=aluno).select_related('disciplina')
        if ano:
            notas_do_aluno = notas_do_aluno.filter(turma__ano_letivo=ano)
        notas_qs = list(notas_do_aluno)
        if not disciplinas:
            disciplinas_vistas = {}
            for n in notas_qs:
                if n.disciplina and n.disciplina_id not in disciplinas_vistas:
                    disciplinas_vistas[n.disciplina_id] = n.disciplina
            disciplinas = list(disciplinas_vistas.values())

        notas_map = {(n.disciplina_id, n.periodo): n for n in notas_qs}

        disciplinas_data = []
        t1_valores = []
        t2_valores = []
        t3_valores = []
        mfd_valores = []

        def extrair_nota(n_obj):
            if not n_obj:
                return None
            tem_av = any(
                getattr(n_obj, c, None) is not None and getattr(n_obj, c, 0) > 0
                for c in ['teste1', 'teste2', 'teste3', 'teste4', 'trabalho', 'avaliacao_trimestral']
            )
            if tem_av or (n_obj.media_final is not None and n_obj.media_final > 0) or n_obj.anotacao:
                return n_obj.media_final
            return None

        for d in disciplinas:
            n_t1 = notas_map.get((d.id, '1_TRIMESTRE'))
            n_t2 = notas_map.get((d.id, '2_TRIMESTRE'))
            n_t3 = notas_map.get((d.id, '3_TRIMESTRE'))

            pub_t1 = '1_TRIMESTRE' in trimestres_publicados
            pub_t2 = '2_TRIMESTRE' in trimestres_publicados
            pub_t3 = '3_TRIMESTRE' in trimestres_publicados

            v_t1 = extrair_nota(n_t1) if pub_t1 else None
            v_t2 = extrair_nota(n_t2) if pub_t2 else None
            v_t3 = extrair_nota(n_t3) if pub_t3 else None

            if v_t1 is not None: t1_valores.append(v_t1)
            if v_t2 is not None: t2_valores.append(v_t2)
            if v_t3 is not None: t3_valores.append(v_t3)

            # MFD calculada
            if v_t1 is not None and v_t2 is not None and v_t3 is not None:
                mfd = round((v_t1 + v_t2 + v_t3) / 3, 1)
                mfd_final = int(round(mfd))
                mfd_valores.append(mfd)
            else:
                mfd_final = None

            # Determinar a nota em exibição de acordo com o período solicitado
            if periodo_solicitado == '1_TRIMESTRE':
                nota_exibicao = v_t1
                faltas_exibicao = n_t1.faltas if n_t1 else 0
                res_exibicao = n_t1.resultado if (n_t1 and v_t1 is not None) else ('Aguardando' if pub_t1 else 'Não Publicado')
            elif periodo_solicitado == '2_TRIMESTRE':
                nota_exibicao = v_t2
                faltas_exibicao = n_t2.faltas if n_t2 else 0
                res_exibicao = n_t2.resultado if (n_t2 and v_t2 is not None) else ('Aguardando' if pub_t2 else 'Não Publicado')
            elif periodo_solicitado == '3_TRIMESTRE':
                nota_exibicao = v_t3
                faltas_exibicao = n_t3.faltas if n_t3 else 0
                res_exibicao = n_t3.resultado if (n_t3 and v_t3 is not None) else ('Aguardando' if pub_t3 else 'Não Publicado')
            else:  # TODOS
                nota_exibicao = mfd_final
                faltas_exibicao = (n_t1.faltas if (n_t1 and pub_t1) else 0) + (n_t2.faltas if (n_t2 and pub_t2) else 0) + (n_t3.faltas if (n_t3 and pub_t3) else 0)
                if mfd_final is not None:
                    res_exibicao = 'Aprovado' if mfd_final >= 9.5 else 'Reprovado'
                else:
                    res_exibicao = 'Em Curso'

            def criar_detalhe(n_obj, pub):
                if not pub:
                    return {'publicado': False, 'mensagem': 'Não publicado'}
                if not n_obj:
                    return {
                        'publicado': True, 'teste1': None, 'teste2': None, 'teste3': None, 'teste4': None,
                        'trabalho': None, 'avaliacao_trimestral': None, 'media_final': None, 'faltas': 0,
                        'comportamento': '', 'anotacao': None, 'resultado': 'Sem Nota'
                    }
                return {
                    'publicado': True,
                    'teste1': n_obj.teste1,
                    'teste2': n_obj.teste2,
                    'teste3': n_obj.teste3,
                    'teste4': n_obj.teste4,
                    'trabalho': n_obj.trabalho,
                    'avaliacao_trimestral': n_obj.avaliacao_trimestral,
                    'media_final': n_obj.media_final,
                    'faltas': n_obj.faltas,
                    'comportamento': n_obj.comportamento or '',
                    'anotacao': n_obj.anotacao or '',
                    'resultado': n_obj.resultado or ('Aprovado' if (n_obj.media_final or 0) >= 9.5 else 'Reprovado')
                }

            disciplinas_data.append({
                'id': str(d.id),
                'nome': d.nome,
                'codigo': d.codigo or '',
                't1': v_t1,
                't2': v_t2,
                't3': v_t3,
                'mfd': mfd_final,
                'mediaFinal': nota_exibicao,
                'faltas': faltas_exibicao,
                'resultado': res_exibicao,
                'publicadoT1': pub_t1,
                'publicadoT2': pub_t2,
                'publicadoT3': pub_t3,
                'detalhes': {
                    '1_TRIMESTRE': criar_detalhe(n_t1, pub_t1),
                    '2_TRIMESTRE': criar_detalhe(n_t2, pub_t2),
                    '3_TRIMESTRE': criar_detalhe(n_t3, pub_t3),
                }
            })

        # Média Geral e Situação Conforme Período Selecionado
        if periodo_solicitado == '1_TRIMESTRE':
            med_geral = round(sum(t1_valores) / len(t1_valores), 1) if t1_valores else None
            sit_geral = ('APROVADO' if med_geral >= 9.5 else 'REPROVADO') if med_geral is not None else 'Pendente'
        elif periodo_solicitado == '2_TRIMESTRE':
            med_geral = round(sum(t2_valores) / len(t2_valores), 1) if t2_valores else None
            sit_geral = ('APROVADO' if med_geral >= 9.5 else 'REPROVADO') if med_geral is not None else 'Pendente'
        elif periodo_solicitado == '3_TRIMESTRE':
            med_geral = round(sum(t3_valores) / len(t3_valores), 1) if t3_valores else None
            sit_geral = ('APROVADO' if med_geral >= 9.5 else 'REPROVADO') if med_geral is not None else 'Pendente'
        else:  # TODOS
            if mfd_valores:
                med_geral = round(sum(mfd_valores) / len(mfd_valores), 1)
                sit_geral = 'APROVADO' if med_geral >= 9.5 else 'REPROVADO'
            elif t1_valores or t2_valores or t3_valores:
                todos_pts = t1_valores + t2_valores + t3_valores
                med_geral = round(sum(todos_pts) / len(todos_pts), 1)
                sit_geral = 'EM_CURSO'
            else:
                med_geral = None
                sit_geral = 'Pendente'

        # Regra do portal: a média só é mostrada quando TODAS as disciplinas têm nota no período em exibição.
        if periodo_solicitado == '1_TRIMESTRE':
            n_com_nota = len(t1_valores)
        elif periodo_solicitado == '2_TRIMESTRE':
            n_com_nota = len(t2_valores)
        elif periodo_solicitado == '3_TRIMESTRE':
            n_com_nota = len(t3_valores)
        else:
            n_com_nota = len(mfd_valores)
        media_completa = bool(disciplinas_data) and n_com_nota == len(disciplinas_data)
        if not media_completa:
            med_geral = None
            sit_geral = 'Pendente'

        med_t1_geral = round(sum(t1_valores) / len(t1_valores), 1) if t1_valores else None
        med_t2_geral = round(sum(t2_valores) / len(t2_valores), 1) if t2_valores else None
        med_t3_geral = round(sum(t3_valores) / len(t3_valores), 1) if t3_valores else None
        med_anual_geral = round(sum(mfd_valores) / len(mfd_valores), 1) if mfd_valores else None

        total_disc = len(disciplinas_data)

        def _so_se_completa(media, qtd):
            return media if (total_disc and qtd == total_disc) else None

        resumo_trimestres = {
            '1_TRIMESTRE': {'media': _so_se_completa(med_t1_geral, len(t1_valores)), 'publicado': '1_TRIMESTRE' in trimestres_publicados, 'nome': 'I Trimestre'},
            '2_TRIMESTRE': {'media': _so_se_completa(med_t2_geral, len(t2_valores)), 'publicado': '2_TRIMESTRE' in trimestres_publicados, 'nome': 'II Trimestre'},
            '3_TRIMESTRE': {'media': _so_se_completa(med_t3_geral, len(t3_valores)), 'publicado': '3_TRIMESTRE' in trimestres_publicados, 'nome': 'III Trimestre'},
            'TODOS': {'media': _so_se_completa(med_anual_geral, len(mfd_valores)), 'publicado': True, 'nome': 'Todos os Trimestres'}
        }

        retorno_payload = {
            'permitirVisualizacaoNotas': True,
            'publicacaoNotasTrimestre': pub_trimestre,
            'modoPublicacaoNotas': modo_pub,
            'infoPeriodo': info_periodo,
            'trimestresPublicados': trimestres_publicados,
            'periodoVisualizacao': periodo_solicitado,
            'mediaGeral': med_geral,
            'mediaCompleta': media_completa,
            'situacao': sit_geral,
            'disciplinas': disciplinas_data,
            'resumoTrimestres': resumo_trimestres,
            'aluno': {
                'id': str(aluno.id),
                'nome': aluno.nome,
                'apelido': aluno.apelido or '',
                'matricula': aluno.matricula,
                'turma': aluno.turma.nome if aluno.turma else '-',
                'classe': aluno.classe or (aluno.turma.grau_ano if aluno.turma else '-')
            },
            'anoLetivo': ano or (str(aluno.turma.ano_letivo) if aluno.turma else ''),
        }

        return Response({
            'success': True,
            'data': retorno_payload
        })

class AlunoMePagamentosView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        alvo = aluno_alvo_id(request)
        if not alvo:
            return Response({'success': False, 'message': 'Não autorizado.'}, status=status.HTTP_403_FORBIDDEN)
        pagamentos = Pagamento.objects.filter(aluno_id=alvo)
        ano = request.query_params.get('ano')
        if ano:
            filtro_ano = Q(mes_referencia__startswith=str(ano))
            if str(ano).isdigit():
                filtro_ano |= Q(data_vencimento__year=int(ano))
            pagamentos = pagamentos.filter(filtro_ano)
        pagamentos = pagamentos.order_by('-data_vencimento')
        data = [{
            'id': str(p.id),
            'descricao': p.descricao,
            'mes_referencia': p.mes_referencia,
            'valor': str(p.valor),
            'valor_pago': str(p.valor_pago),
            'status': p.status,
            'data_vencimento': p.data_vencimento,
            'data_pagamento': p.data_pagamento,
            'metodo_pagamento': p.metodo_pagamento,
            'recibo_numero': p.recibo_numero,
            'comunicado_em': p.comunicado_em,
            'comunicado_referencia': p.comunicado_referencia
        } for p in pagamentos]
        aluno = Aluno.objects.filter(id=alvo).select_related('escola').first()
        return Response({'success': True, 'data': data,
                         'contas_escola': contas_da_escola(aluno.escola if aluno else None)})

    def post(self, request):
        ids = educandos_ids(request.user)
        if not ids:
            return Response({'success': False, 'message': 'Acesso exclusivo para alunos autenticados.'}, status=status.HTTP_403_FORBIDDEN)

        pagamento_id = request.data.get('pagamento_id') or request.data.get('id')
        if not pagamento_id:
            return Response({'success': False, 'message': 'O ID do pagamento é obrigatório.'}, status=status.HTTP_400_BAD_REQUEST)

        # Só mensalidades de um dos seus educandos (o encarregado pode pagar a de qualquer um deles)
        pagamento = Pagamento.objects.filter(id=pagamento_id, aluno_id__in=ids).first()
        if not pagamento:
            return Response({'success': False, 'message': 'Mensalidade não encontrada para este aluno.'}, status=status.HTTP_404_NOT_FOUND)

        if pagamento.status in ('PAGO', 'CANCELADO'):
            return Response({'success': False, 'message': 'Esta mensalidade não está em dívida.'}, status=status.HTTP_400_BAD_REQUEST)
        registadas = carteiras_da_escola(contas_da_escola(pagamento.escola))
        if not registadas:
            return Response({'success': False, 'message': 'Aguarde o cadastro das contas pela escola.'},
                            status=status.HTTP_400_BAD_REQUEST)
        if metodo_oficial(request.data.get('metodo_pagamento')) not in (None, *registadas):
            return Response({'success': False, 'message': 'A escola não tem essa carteira móvel registada.'},
                            status=status.HTTP_400_BAD_REQUEST)
        referencia = str(request.data.get('referencia', '')).strip()[:100]
        if not referencia:
            return Response({'success': False, 'message': 'Indique a referência da transacção (está na mensagem do M-Pesa ou e-Mola).'},
                            status=status.HTTP_400_BAD_REQUEST)
        metodo = metodo_oficial(request.data.get('metodo_pagamento'))
        if metodo not in ('MPESA', 'EMOLA'):
            return Response({'success': False, 'message': 'Seleccione a carteira móvel que usou: M-Pesa ou e-Mola.'},
                            status=status.HTTP_400_BAD_REQUEST)

        # O portal só COMUNICA o pagamento: o estado, o valor pago e o recibo são da escola, depois de confirmar.
        pagamento.comunicado_em = timezone.now()
        pagamento.comunicado_metodo = metodo
        pagamento.comunicado_referencia = referencia
        pagamento.comunicado_telefone = str(request.data.get('telefone', '')).strip()[:20]
        pagamento.save(update_fields=['comunicado_em', 'comunicado_metodo', 'comunicado_referencia',
                                      'comunicado_telefone', 'updated_at'])
        registrar_auditoria(request.user, pagamento.escola, 'PAGAMENTO', 'COMUNICACAO', pagamento.id,
                            f'Pagamento comunicado pelo portal ({metodo}, ref. {referencia})')

        return Response({
            'success': True,
            'aguarda_confirmacao': True,
            'message': 'Pagamento comunicado. Fica a aguardar a confirmação da escola; o recibo é emitido depois de confirmado.',
            'referencia': referencia
        })


from .models import PresencaAluno, TransferenciaAnulacao
from .serializers import PresencaAlunoSerializer, TransferenciaAnulacaoSerializer
from apps.accounts.audit import registrar_auditoria
from common.utils.tenant import get_tenant_escola

class PresencaAlunoViewSet(viewsets.ModelViewSet):
    """Presenças/faltas dos alunos. Só o PROFESSOR (nas suas alocações) lança; os restantes perfis consultam."""
    queryset = PresencaAluno.objects.all()
    serializer_class = PresencaAlunoSerializer
    permission_classes = [permissions.IsAuthenticated]

    PERFIS_ESCRITA = ('PROFESSOR', 'SUPERADMIN')

    def _exigir_escrita(self):
        from rest_framework.exceptions import PermissionDenied
        if getattr(self.request.user, 'role', '') not in self.PERFIS_ESCRITA:
            raise PermissionDenied('Apenas o professor pode lançar presenças e faltas.')

    def _exigir_alocacao(self, turma_id, disciplina_id):
        """Professor só lança na turma+disciplina que lhe foram atribuídas."""
        from rest_framework.exceptions import PermissionDenied
        user = self.request.user
        if getattr(user, 'role', '') != 'PROFESSOR':
            return
        from apps.professores.models import AlocacaoDocente
        prof_id = getattr(user, 'professor_id', None)
        if not prof_id or not AlocacaoDocente.objects.filter(
            professor_id=prof_id, turma_id=turma_id, disciplina_id=disciplina_id
        ).exists():
            raise PermissionDenied('Esta turma/disciplina não está atribuída ao seu perfil.')

    @staticmethod
    def _uuid_ou_400(valor, nome):
        import uuid as _uuid
        from rest_framework.exceptions import ValidationError
        try:
            return str(_uuid.UUID(str(valor)))
        except ValueError:
            raise ValidationError({nome: 'Identificador inválido.'})

    @staticmethod
    def _data_ou_400(valor, nome):
        from datetime import date
        from rest_framework.exceptions import ValidationError
        try:
            return date.fromisoformat(str(valor)[:10])
        except ValueError:
            raise ValidationError({nome: 'Data inválida (use AAAA-MM-DD).'})

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, 'role', '')
        escola = get_tenant_escola(self.request)
        qs = PresencaAluno.objects.all()
        if escola:
            qs = qs.filter(escola=escola)
        elif role != 'SUPERADMIN' and user.escola:
            qs = qs.filter(escola=user.escola)
        elif role != 'SUPERADMIN':
            return PresencaAluno.objects.none()

        if role in ('ALUNO', 'ENCARREGADO'):
            # Só o próprio educando; sem vínculo (aluno_id) não vê nada (antes o encarregado via a escola toda).
            ids = educandos_ids(user)
            if not ids:
                return PresencaAluno.objects.none()
            qs = qs.filter(aluno__id__in=ids)
        elif role == 'PROFESSOR':
            prof_id = getattr(user, 'professor_id', None)
            if not prof_id:
                return PresencaAluno.objects.none()
            from apps.professores.models import AlocacaoDocente
            turma_ids = AlocacaoDocente.objects.filter(professor_id=prof_id).values_list('turma_id', flat=True)
            qs = qs.filter(turma_id__in=list(turma_ids))

        params = self.request.query_params
        for chave, campo in (('turma_id', 'turma_id'), ('aluno_id', 'aluno_id'), ('disciplina_id', 'disciplina_id')):
            if params.get(chave):
                qs = qs.filter(**{campo: self._uuid_ou_400(params[chave], chave)})
        if params.get('data'):
            qs = qs.filter(data=self._data_ou_400(params['data'], 'data'))
        ano = params.get('ano_letivo') or params.get('ano')
        if ano and str(ano).upper() != 'TODOS':
            qs = qs.filter(turma__ano_letivo=ano)
        return qs.select_related('aluno', 'turma', 'disciplina', 'escola').order_by('-data', 'aluno__nome')

    def perform_create(self, serializer):
        self._exigir_escrita()
        d = serializer.validated_data
        self._exigir_alocacao(d['turma'].id, d['disciplina'].id if d.get('disciplina') else None)
        escola = get_tenant_escola(self.request) or getattr(self.request.user, 'escola', None)
        prof_id = getattr(self.request.user, 'professor_id', None)
        serializer.save(escola=escola, professor_id=prof_id, registado_por=self.request.user)

    def perform_update(self, serializer):
        self._exigir_escrita()
        inst = serializer.instance
        self._exigir_alocacao(inst.turma_id, inst.disciplina_id)
        serializer.save()

    def perform_destroy(self, instance):
        self._exigir_escrita()


        instance.delete()

    @action(detail=False, methods=['post'], url_path='lote')
    def lote(self, request):
        """Lança (upsert) a assiduidade de uma turma/disciplina/data numa só operação."""
        from datetime import date
        from django.db import transaction
        self._exigir_escrita()
        body = request.data
        turma_id, disciplina_id, data_txt = body.get('turma'), body.get('disciplina'), body.get('data')
        registos = body.get('registos') or []
        if not (turma_id and disciplina_id and data_txt):
            return Response({'success': False, 'message': 'Turma, disciplina e data são obrigatórias.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            aulas = int(body.get('aulas'))
        except (TypeError, ValueError):
            aulas = 0
        if aulas not in (1, 2):
            return Response({'success': False, 'message': 'Indique se é 1 aula (simples) ou aula dupla (2 aulas).'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            data = date.fromisoformat(str(data_txt)[:10])
        except ValueError:
            return Response({'success': False, 'message': 'Data inválida.'}, status=status.HTTP_400_BAD_REQUEST)
        if data > timezone.localdate():
            return Response({'success': False, 'message': 'Não é possível lançar presenças em datas futuras.'}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(registos, list) or not registos:
            return Response({'success': False, 'message': 'Nenhum registo para guardar.'}, status=status.HTTP_400_BAD_REQUEST)

        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        turma = Turma.objects.filter(id=turma_id, escola=escola).first() if escola else None
        if not turma:
            return Response({'success': False, 'message': 'Turma não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        self._exigir_alocacao(turma.id, disciplina_id)

        estados = {c[0] for c in PresencaAluno.STATUS_CHOICES}
        alunos_ok = {str(i) for i in Aluno.objects.filter(escola=escola, turma=turma).values_list('id', flat=True)}
        prof_id = getattr(request.user, 'professor_id', None)
        guardados = 0
        with transaction.atomic():
            for r in registos:
                aluno_id, st = str(r.get('aluno', '')), r.get('status')
                if aluno_id not in alunos_ok or st not in estados:
                    return Response({'success': False, 'message': 'Registo inválido: aluno fora da turma ou estado desconhecido.'}, status=status.HTTP_400_BAD_REQUEST)
                # Faltas justificadas: marcada como justificada pelo professor = todas as faltas da aula;
                # mantém-se o que a direcção já justificou (limitado às novas faltas); sem falta, nada a justificar.
                existente = PresencaAluno.objects.filter(aluno_id=aluno_id, turma=turma, disciplina_id=disciplina_id, data=data).first()
                if st == 'FALTA_JUSTIFICADA':
                    just = aulas
                elif st == 'FALTA_INJUSTIFICADA' and existente:
                    just = min(existente.aulas_justificadas or 0, aulas)
                else:
                    just = 0
                PresencaAluno.objects.update_or_create(
                    aluno_id=aluno_id, turma=turma, disciplina_id=disciplina_id, data=data,
                    defaults={
                        'escola': escola, 'professor_id': prof_id, 'status': st, 'aulas': aulas,
                        'aulas_justificadas': just,
                        'observacao': str(r.get('observacao') or '')[:255], 'registado_por': request.user,
                    },
                )
                guardados += 1
        return Response({'success': True, 'guardados': guardados})

    PERFIS_JUSTIFICAR = ('DIRECTOR_ESCOLA', 'ADMIN_ESCOLA', 'DAP', 'CHEFE_SECRETARIA', 'SECRETARIA', 'SUPERADMIN')

    @action(detail=True, methods=['post'], url_path='justificar')
    def justificar(self, request, pk=None):
        """Secretaria/direcção converte uma falta injustificada em justificada (com motivo, auditado)."""
        from rest_framework.exceptions import PermissionDenied
        if getattr(request.user, 'role', '') not in self.PERFIS_JUSTIFICAR:
            raise PermissionDenied('Sem permissão para justificar faltas.')
        reg = self.get_object()
        motivo = str(request.data.get('motivo') or '').strip()[:255]
        if not motivo:
            return Response({'success': False, 'message': 'Indique o motivo da justificação.'}, status=status.HTTP_400_BAD_REQUEST)
        if reg.status != 'FALTA_INJUSTIFICADA':
            return Response({'success': False, 'message': 'Só é possível justificar faltas injustificadas.'}, status=status.HTTP_400_BAD_REQUEST)
        antes = {'status': reg.status}
        reg.status = 'FALTA_JUSTIFICADA'
        reg.aulas_justificadas = reg.aulas or 1
        reg.justificacao = motivo
        reg.justificada_por = request.user
        reg.justificada_em = timezone.now()
        reg.save(update_fields=['status', 'aulas_justificadas', 'justificacao', 'justificada_por', 'justificada_em', 'updated_at'])
        registrar_auditoria(usuario=request.user, escola=reg.escola, entidade='PresencaAluno', acao='JUSTIFICAR',
                            objeto_id=str(reg.id), descricao=f'Falta de {reg.data} justificada: {motivo}',
                            antes=antes, depois={'status': reg.status})
        return Response({'success': True, 'presenca': PresencaAlunoSerializer(reg).data})

    @action(detail=False, methods=['get'], url_path='resumo')
    def resumo(self, request):
        """Assiduidade agregada por aluno (filtros: ano_letivo, turma_id, disciplina_id, data_inicio, data_fim).
        Só dados reais; sem registos devolve lista vazia."""
        from . import services_assiduidade as svc
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        limite = getattr(escola, 'limite_faltas_percent', None)
        resultados = svc.calcular_resumo(self._qs_resumo(), limite, escola)
        return Response({'success': True, 'limite_percent': limite,
                         'total_em_risco': sum(1 for r in resultados if r['em_risco']),
                         'resultados': resultados})

    @action(detail=False, methods=['get'], url_path='faltas-trimestre')
    def faltas_trimestre(self, request):
        """Faltas (justificadas + injustificadas) de um aluno numa disciplina durante um trimestre,
        contadas a partir das presenças reais. Serve de sugestão para o campo 'Faltas' da caderneta/pauta."""
        from datetime import date
        p = request.query_params
        aluno_id, disciplina_id = p.get('aluno_id'), p.get('disciplina_id')
        tri = {'1_TRIMESTRE': 1, '2_TRIMESTRE': 2, '3_TRIMESTRE': 3}.get(p.get('trimestre', ''))
        if not (aluno_id and disciplina_id and tri):
            return Response({'success': False, 'message': 'Aluno, disciplina e trimestre são obrigatórios.'}, status=status.HTTP_400_BAD_REQUEST)
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        from .services_assiduidade import _intervalos_trimestres
        ini, fim = _intervalos_trimestres(escola).get(tri, (None, None)) if escola else (None, None)
        if not (ini and fim):
            return Response({'success': False, 'message': f'As datas do {tri}º trimestre não estão configuradas no Calendário Oficial de Prazos.'},
                            status=status.HTTP_400_BAD_REQUEST)
        qs = self.get_queryset().order_by().filter(aluno_id=aluno_id, disciplina_id=disciplina_id, data__gte=ini, data__lte=fim)
        if p.get('turma_id'):
            qs = qs.filter(turma_id=p['turma_id'])
        total = qs.count()
        # Faltas ponderadas: aula simples = 1 falta, aula dupla = 2 faltas
        from django.db.models import Sum
        agg = qs.filter(status__in=('FALTA_JUSTIFICADA', 'FALTA_INJUSTIFICADA')).aggregate(b=Sum('aulas'), j=Sum('aulas_justificadas'))
        faltas = (agg['b'] or 0) - (agg['j'] or 0)  # efectivas: já descontadas as justificadas
        return Response({'success': True, 'faltas': faltas, 'aulas_registadas': total,
                         'de': ini.isoformat(), 'ate': fim.isoformat()})

    PERFIS_LIMITE = ('DIRECTOR_ESCOLA', 'ADMIN_ESCOLA', 'SUPERADMIN')

    @action(detail=False, methods=['get', 'post'], url_path='limite')
    def limite(self, request):
        """Limite de faltas (%) a partir do qual o aluno entra na lista de risco. Vazio/null desactiva os alertas."""
        from rest_framework.exceptions import PermissionDenied
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        if not escola:
            return Response({'success': False, 'message': 'Escola não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        if request.method == 'POST':
            if getattr(request.user, 'role', '') not in self.PERFIS_LIMITE:
                raise PermissionDenied('Apenas a direcção define o limite de faltas.')
            bruto = request.data.get('limite_percent')
            if bruto in (None, ''):
                novo = None
            else:
                try:
                    novo = int(bruto)
                except (TypeError, ValueError):
                    return Response({'success': False, 'message': 'Limite inválido.'}, status=status.HTTP_400_BAD_REQUEST)
                if not 1 <= novo <= 100:
                    return Response({'success': False, 'message': 'O limite deve estar entre 1 e 100 %.'}, status=status.HTTP_400_BAD_REQUEST)
            escola.limite_faltas_percent = novo
            escola.save(update_fields=['limite_faltas_percent'])
            registrar_auditoria(usuario=request.user, escola=escola, entidade='Escola', acao='LIMITE_FALTAS',
                                objeto_id=str(escola.id), descricao=f'Limite de faltas definido para {novo}',
                                depois={'limite_faltas_percent': novo})
        return Response({'success': True, 'limite_percent': escola.limite_faltas_percent})

    @action(detail=True, methods=['post'], url_path='pedir-justificacao')
    def pedir_justificacao(self, request, pk=None):
        """Aluno/encarregado pede a justificação de uma falta injustificada do próprio educando.
        A decisão continua a ser da secretaria/direcção (endpoint `justificar`)."""
        from rest_framework.exceptions import PermissionDenied
        if getattr(request.user, 'role', '') not in ('ALUNO', 'ENCARREGADO'):
            raise PermissionDenied('Apenas o aluno ou o encarregado pedem justificação.')
        reg = self.get_object()  # já restrito ao educando do utilizador
        motivo = str(request.data.get('motivo') or '').strip()[:255]
        if not motivo:
            return Response({'success': False, 'message': 'Indique o motivo do pedido.'}, status=status.HTTP_400_BAD_REQUEST)
        if reg.status != 'FALTA_INJUSTIFICADA':
            return Response({'success': False, 'message': 'Só se pede justificação de faltas injustificadas.'}, status=status.HTTP_400_BAD_REQUEST)
        reg.pedido_justificacao = motivo
        reg.pedido_justificacao_em = timezone.now()
        reg.save(update_fields=['pedido_justificacao', 'pedido_justificacao_em', 'updated_at'])
        registrar_auditoria(usuario=request.user, escola=reg.escola, entidade='PresencaAluno', acao='PEDIDO_JUSTIFICACAO',
                            objeto_id=str(reg.id), descricao=f'Pedido de justificação da falta de {reg.data}: {motivo}')
        return Response({'success': True, 'presenca': PresencaAlunoSerializer(reg).data})

    def _qs_resumo(self):
        qs = self.get_queryset().order_by()
        p = self.request.query_params
        if p.get('data_inicio'):
            qs = qs.filter(data__gte=self._data_ou_400(p['data_inicio'], 'data_inicio'))
        if p.get('data_fim'):
            qs = qs.filter(data__lte=self._data_ou_400(p['data_fim'], 'data_fim'))
        return qs

    @action(detail=False, methods=['get'], url_path='trimestre')
    def trimestre(self, request):
        """Trimestre (1-3) a que pertence a data indicada, segundo o calendário da escola."""
        from . import services_assiduidade as svc
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        data = self._data_ou_400(request.query_params.get('data', ''), 'data')
        return Response({'success': True, 'trimestre': svc.trimestre_da_data(data, escola)})

    def _qs_geral(self):
        """Presenças filtradas por turma, classe, secção/área, disciplina, ano e datas.
        O professor só vê as suas próprias (turma, disciplina)."""
        from django.db.models import Q
        qs = self._qs_resumo()
        p = self.request.query_params
        if p.get('classe'):
            qs = qs.filter(turma__grau_ano=p['classe'])
        if p.get('area'):
            qs = qs.filter(turma__area=p['area'])
        if getattr(self.request.user, 'role', '') == 'PROFESSOR':
            from apps.professores.models import AlocacaoDocente
            pares = AlocacaoDocente.objects.filter(professor_id=getattr(self.request.user, 'professor_id', None))
            cond = Q(pk__in=[])
            for t, d in pares.values_list('turma_id', 'disciplina_id'):
                cond |= Q(turma_id=t, disciplina_id=d)
            qs = qs.filter(cond)
        return qs

    def _aplicar_periodo(self, qs, escola):
        """Período do relatório: ANO (todo), T1/T2/T3 (datas do Calendário Oficial de Prazos) ou datas personalizadas."""
        from rest_framework.exceptions import ValidationError
        from . import services_faltas as sf
        periodo = (self.request.query_params.get('periodo') or 'ANO').upper()
        if periodo in ('T1', 'T2', 'T3'):
            iv = sf.periodo_do_calendario(escola, periodo)
            if not iv:
                raise ValidationError({'periodo': f'As datas do {periodo[-1]}.º trimestre não estão configuradas no Calendário Oficial de Prazos de Lançamento.'})
            qs = qs.filter(data__gte=iv[0], data__lte=iv[1])
        return qs

    def _filtros_texto(self, escola):
        from apps.disciplinas.models import Disciplina
        p = self.request.query_params
        turma = Turma.objects.filter(id=self._uuid_ou_400(p['turma_id'], 'turma_id'), escola=escola).first() if p.get('turma_id') and escola else None
        disc = Disciplina.objects.filter(id=self._uuid_ou_400(p['disciplina_id'], 'disciplina_id'), escola=escola).first() if p.get('disciplina_id') and escola else None
        periodo = (p.get('periodo') or 'ANO').upper()
        rot_periodo = {'ANO': 'Ano lectivo completo', 'T1': '1.º Trimestre', 'T2': '2.º Trimestre', 'T3': '3.º Trimestre'}.get(periodo, '')
        return {
            'Ano lectivo': p.get('ano_letivo') or p.get('ano') or '', 'Classe': p.get('classe', ''),
            'Secção / Área': p.get('area', ''), 'Turma': turma.nome if turma else '',
            'Disciplina': disc.nome if disc else '', 'Período': rot_periodo,
            'De': p.get('data_inicio', ''), 'Até': p.get('data_fim', ''),
        }

    @action(detail=False, methods=['get'], url_path='faltas-geral')
    def faltas_geral(self, request):
        """Lista geral: um aluno por linha, disciplinas na horizontal com faltas efectivas do 1.º/2.º/3.º trimestre
        (já descontadas as justificadas) e coluna de faltas justificadas por disciplina.
        Filtros: ano_letivo, classe, area, turma_id, disciplina_id, periodo (ANO|T1|T2|T3), data_inicio, data_fim.
        `formato=pdf|xlsx` descarrega; `modo=detalhado` descarrega cada falta com a sua data."""
        from django.http import HttpResponse
        from rest_framework.exceptions import ValidationError
        from . import services_faltas as sf
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        qs = self._aplicar_periodo(self._qs_geral(), escola)
        formato = (request.query_params.get('formato') or '').lower()
        modo = (request.query_params.get('modo') or 'resumo').lower()
        if not formato:
            return Response({'success': True, **sf.montar_pivot(qs, escola)})
        if formato not in ('pdf', 'xlsx') or modo not in ('resumo', 'detalhado'):
            raise ValidationError({'formato': 'Use formato=pdf|xlsx e modo=resumo|detalhado.'})
        filtros = self._filtros_texto(escola)
        if modo == 'detalhado':
            det = sf.montar_detalhe(qs, escola)
            dados = sf.gerar_detalhe_xlsx(det, escola, filtros) if formato == 'xlsx' else sf.gerar_detalhe_pdf(det, escola, filtros)
            nome = 'faltas-detalhadas'
        else:
            pv = sf.montar_pivot(qs, escola)
            dados = sf.gerar_pivot_xlsx(pv, escola, filtros) if formato == 'xlsx' else sf.gerar_pivot_pdf(pv, escola, filtros)
            nome = 'faltas-acumuladas'
        tipo = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if formato == 'xlsx' else 'application/pdf'
        resp = HttpResponse(dados, content_type=tipo)
        resp['Content-Disposition'] = f'attachment; filename="{nome}.{formato}"'
        return resp

    @action(detail=False, methods=['get'], url_path='faltas-detalhe')
    def faltas_detalhe(self, request):
        """Cada falta (data, disciplina, trimestre, tipo de aula, justificadas/efectivas) + justificações do aluno."""
        from . import services_faltas as sf
        from .models import JustificacaoFalta
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        qs = self._aplicar_periodo(self._qs_geral(), escola)
        det = sf.montar_detalhe(qs, escola)
        justs = []
        if request.query_params.get('aluno_id'):
            js = JustificacaoFalta.objects.filter(escola=escola, aluno_id=self._uuid_ou_400(request.query_params['aluno_id'], 'aluno_id')) \
                .select_related('disciplina', 'justificada_por')
            justs = [{'id': str(j.id), 'disciplina': j.disciplina.nome if j.disciplina else '', 'trimestre': j.trimestre,
                      'quantidade': j.quantidade, 'motivo': j.motivo, 'anulada': j.anulada,
                      'data': j.created_at.date().isoformat(),
                      'por': getattr(j.justificada_por, 'nome', '') or getattr(j.justificada_por, 'email', '')} for j in js]
        return Response({'success': True, 'faltas': det, 'justificacoes': justs})

    @action(detail=False, methods=['post'], url_path='justificar-faltas')
    def justificar_faltas(self, request):
        """Justifica N faltas (as mais antigas primeiro) de um aluno numa disciplina e trimestre;
        as faltas efectivas (caderneta, lista geral) descem de imediato."""
        from rest_framework.exceptions import PermissionDenied
        from . import services_faltas as sf
        if getattr(request.user, 'role', '') not in self.PERFIS_JUSTIFICAR:
            raise PermissionDenied('Sem permissão para justificar faltas.')
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        b = request.data
        aluno = Aluno.objects.filter(id=self._uuid_ou_400(b.get('aluno'), 'aluno'), escola=escola).first() if escola else None
        if not aluno:
            return Response({'success': False, 'message': 'Aluno não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        disc_id = self._uuid_ou_400(b.get('disciplina'), 'disciplina')
        try:
            tri, qtd = int(b.get('trimestre')), int(b.get('quantidade'))
        except (TypeError, ValueError):
            return Response({'success': False, 'message': 'Trimestre e número de faltas devem ser inteiros.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            j = sf.justificar_faltas(escola, request.user, aluno.id, disc_id, tri, qtd, b.get('motivo'))
        except sf.ErroJustificacao as e:
            return Response({'success': False, 'message': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        registrar_auditoria(usuario=request.user, escola=escola, entidade='PresencaAluno', acao='JUSTIFICAR_FALTAS',
                            objeto_id=str(aluno.id), descricao=f'{qtd} falta(s) justificada(s) no {tri}.º trimestre: {j.motivo}',
                            depois={'quantidade': qtd, 'trimestre': tri, 'disciplina': disc_id})
        return Response({'success': True, 'justificacao': str(j.id), 'quantidade': qtd})

    @action(detail=False, methods=['post'], url_path='anular-justificacao')
    def anular_justificacao(self, request):
        """Anula uma justificação: as faltas abatidas voltam a contar."""
        from rest_framework.exceptions import PermissionDenied
        from . import services_faltas as sf
        from .models import JustificacaoFalta
        if getattr(request.user, 'role', '') not in self.PERFIS_JUSTIFICAR:
            raise PermissionDenied('Sem permissão para anular justificações.')
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        j = JustificacaoFalta.objects.filter(id=self._uuid_ou_400(request.data.get('id'), 'id'), escola=escola).first() if escola else None
        if not j:
            return Response({'success': False, 'message': 'Justificação não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            sf.anular_justificacao(j, request.user)
        except sf.ErroJustificacao as e:
            return Response({'success': False, 'message': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        registrar_auditoria(usuario=request.user, escola=escola, entidade='PresencaAluno', acao='ANULAR_JUSTIFICACAO_FALTAS',
                            objeto_id=str(j.aluno_id), descricao=f'Justificação de {j.quantidade} falta(s) anulada.')
        return Response({'success': True})

    @action(detail=False, methods=['get'], url_path='exportar')
    def exportar(self, request):
        """Exporta o resumo de assiduidade em PDF ou XLSX (Times New Roman), com os mesmos filtros do resumo."""
        from django.http import HttpResponse
        from rest_framework.exceptions import ValidationError
        from apps.disciplinas.models import Disciplina
        from . import services_assiduidade as svc
        formato = (request.query_params.get('formato') or 'pdf').lower()
        if formato not in ('pdf', 'xlsx'):
            raise ValidationError({'formato': 'Use pdf ou xlsx.'})
        p = request.query_params
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        turma = Turma.objects.filter(id=self._uuid_ou_400(p['turma_id'], 'turma_id'), escola=escola).first() if p.get('turma_id') and escola else None
        disc = Disciplina.objects.filter(id=self._uuid_ou_400(p['disciplina_id'], 'disciplina_id'), escola=escola).first() if p.get('disciplina_id') and escola else None
        filtros = {
            'Ano lectivo': p.get('ano_letivo') or p.get('ano') or '',
            'Turma': f'{turma.grau_ano} {turma.nome}' if turma else '',
            'Disciplina': disc.nome if disc else '',
            'De': p.get('data_inicio', ''), 'Até': p.get('data_fim', ''),
        }
        resumo = svc.calcular_resumo(self._qs_resumo(), getattr(escola, 'limite_faltas_percent', None), escola)
        if formato == 'xlsx':
            resp = HttpResponse(svc.gerar_xlsx(resumo, escola, filtros),
                                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        else:
            resp = HttpResponse(svc.gerar_pdf(resumo, escola, filtros), content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="assiduidade.{formato}"'
        return resp
