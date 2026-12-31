import logging
from datetime import timedelta
import uuid
from decimal import Decimal, InvalidOperation
from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.utils import timezone
from django.db import transaction, connection
from django.db.models import Sum, Count, Q, OuterRef, Subquery, IntegerField, functions

logger = logging.getLogger(__name__)

# Campos de contratação (SaaS) que a escola nunca altera sozinha.
CAMPOS_SAAS_SO_SUPERADMIN = (
    'status', 'plano', 'pacote', 'facturar_por_pacote', 'bloqueada_manualmente', 'data_adesao',
)

from .models import Plano, Escola, AssinaturaEscola, AnoLectivo, Pacote
from .pacotes import CATALOGO_FUNCIONALIDADES, PERIODOS_MESES
from . import categorias as categorias_escola
from .serializers import PacoteSerializer, PlanoSerializer, EscolaSerializer, EscolaListSerializer, AssinaturaEscolaSerializer, AnoLectivoSerializer
from apps.accounts.models import Usuario
from apps.accounts.serializers import UsuarioSerializer
from apps.alunos.models import Aluno
from apps.professores.models import Professor
from common.permissions.rbac import IsSuperAdmin, IsEscolaAdmin
from common.permissions.perfis import DireccaoOuPedagogica, PorPerfil, SoDireccao
from common.utils.geografia_mocambique import (
    PROVINCIAS_MOCAMBIQUE,
    CODIGOS_PROVINCIAS_MOCAMBIQUE,
    DISTRITOS_POR_PROVINCIA,
    CARREIRAS_DOCENTES,
    TIPOS_DOCUMENTO,
    ANOTACOES_STATUS,
    COMPORTAMENTOS,
    TIPOS_ESCOLA,
    obter_codigos_orgaos_escola,
    codigo_ja_existe_globalmente,
)


SENHAS_PROIBIDAS = frozenset({
    '123456', '1234567', '12345678', '123456789', '1234567890', '87654321', 'password', 'password1', 'qwerty',
    'qwertyui', 'abcdefgh', 'abc12345', 'senha123', 'sige1234', 'admin123', '11111111', '00000000',
})


def erro_senhas_cadastro(data):
    """Mensagem de erro se alguma senha escolhida no cadastro/edição da escola for fraca; None se estiver tudo bem.

    Campos vazios são aceites (a conta fica no 1.º acesso com a senha inicial); o que for escrito tem de ter o
    mínimo de caracteres do sistema e não pode ser uma senha previsível (ex.: 123456).
    """
    from django.conf import settings
    rotulos = (('adminSenha', 'do Director'), ('dapSenha', 'do Director Pedagógico'), ('secretariaSenha', 'do Chefe da Secretaria'))
    for campo, rotulo in rotulos:
        senha = str(data.get(campo) or '').strip()
        if not senha:
            continue
        if len(senha) < settings.MIN_SENHA_UTILIZADOR:
            return f'A senha {rotulo} deve ter pelo menos {settings.MIN_SENHA_UTILIZADOR} caracteres.'
        if senha.lower() in SENHAS_PROIBIDAS or len(set(senha)) == 1:
            return f'A senha {rotulo} é demasiado previsível. Escolha outra (ou deixe vazio para o sistema gerar uma).'
    return None


def garantir_contas_institucionais_escola(escola, data=None):
    """
    Garante que a Escola possui o código único oficial (ex: 0101S0001) e que as 3 contas institucionais da
    direcção existem, cada uma com o seu código de utilizador oficial (``codigo_escola-ano-sequencial-Luhn``):
      - Director da Escola (Admin Geral / Gabinete do Director)
      - Director Pedagógico (Sub-Admin / Direcção Pedagógica)
      - Chefe da Secretaria (Secretaria)
    Devolve (director, dap, chefe_secretaria).
    """
    from common.utils.codigo_utilizador import codigo_valido, gerar_codigo_utilizador, prefixo_do_perfil

    if not escola:
        return None, None, None

    data = data or {}
    if not escola.codigo_escola:
        escola.save()

    cod_escola = (escola.codigo_escola or '').strip().upper()
    slug_cod = cod_escola.lower() or str(escola.id)[:8].lower()

    def titular(papeis, prefixo):
        # A conta do cargo que já tem código oficial é a titular; só na falta dela se usa a mais antiga.
        do_cargo = list(Usuario.objects.filter(escola=escola, role__in=papeis).order_by('date_joined'))
        return next((u for u in do_cargo if codigo_valido(u.codigo_acesso, cod_escola, prefixo)), None) or (do_cargo[0] if do_cargo else None)

    def garantir(papeis, role, prefixo_email, nome, nome_informado, email_req, senha, telefone):
        prefixo = prefixo_do_perfil(role)       # GD (Director), DP (Pedagógico) ou SECR (Secretaria)
        # O e-mail só reaproveita contas DESTA escola: nunca se puxa (nem se altera a senha de) uma conta de outra
        # instituição ou do Super Admin. Se o e-mail já existir fora, cria-se a conta com um e-mail próprio.
        user = titular(papeis, prefixo) or (Usuario.objects.filter(email__iexact=email_req, escola=escola).first() if email_req else None)
        if not user:
            codigo = gerar_codigo_utilizador(escola, prefixo=prefixo)
            email_cand = email_req or f"{prefixo_email}.{slug_cod}@sige.edu.mz"
            if Usuario.objects.filter(email__iexact=email_cand).exists():
                email_cand = f"{prefixo_email}.{slug_cod}.{str(escola.id)[:4]}@sige.edu.mz"
            return Usuario.objects.create_user(
                email=email_cand,
                password=senha or codigo,
                nome=nome,
                role=role,
                escola=escola,
                telefone=telefone,
                codigo_acesso=codigo,
                senha_redefinida=bool(senha and senha != codigo),
            )
        changed = False
        if user.escola_id != escola.id:
            user.escola = escola
            changed = True
        if not codigo_valido(user.codigo_acesso, cod_escola, prefixo):
            user.codigo_acesso = gerar_codigo_utilizador(escola, exclude_usuario_id=user.id, prefixo=prefixo)
            if not user.senha_redefinida and not senha:
                from common.utils.senha_inicial import garantir_senha_inicial
                garantir_senha_inicial(user)
            changed = True
        if nome_informado:
            user.nome = nome
            changed = True
        if telefone and (user.telefone or '') != telefone:
            user.telefone = telefone
            changed = True
        if senha:
            user.set_password(senha)
            user.senha_redefinida = (senha != user.codigo_acesso)
            changed = True
        if changed:
            user.save()
        return user

    # 1. Director da Escola (Admin Geral)
    admin_nome = (
        data.get('adminNome')
        or data.get('director_nome')
        or escola.director_nome
        or f"Director da Escola ({escola.nome})"
    ).strip()
    admin_user = garantir(
        ['ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'], 'ADMIN_ESCOLA', 'gd', admin_nome,
        bool(data.get('adminNome') or data.get('director_nome')),
        (data.get('adminEmail') or '').strip().lower(), (data.get('adminSenha') or '').strip(),
        (data.get('adminTelefone') or '').strip(),   # contacto do Director: nunca o da instituição
    )

    # 2. Direcção Pedagógica / Director Pedagógico (Sub-Admin)
    dp_nome = (
        data.get('dapNome')
        or data.get('dap_nome')
        or escola.dap_nome
        or f"Direcção Pedagógica ({escola.nome})"
    ).strip()
    dp_user = garantir(
        ['DAP'], 'DAP', 'dp', dp_nome,
        bool(data.get('dapNome') or data.get('dap_nome')),
        (data.get('dapEmail') or '').strip().lower(), (data.get('dapSenha') or '').strip(),
        (data.get('dapTelefone') or '').strip(),
    )

    # 3. Chefe da Secretaria (Secretaria)
    secr_nome = (
        data.get('secretariaNome')
        or data.get('chefe_secretaria_nome')
        or escola.chefe_secretaria_nome
        or f"Chefe da Secretaria ({escola.nome})"
    ).strip()
    secr_user = garantir(
        ['CHEFE_SECRETARIA'], 'CHEFE_SECRETARIA', 'secr', secr_nome,
        bool(data.get('secretariaNome') or data.get('chefe_secretaria_nome')),
        (data.get('secretariaEmail') or '').strip().lower(), (data.get('secretariaSenha') or '').strip(),
        (data.get('secretariaTelefone') or '').strip(),
    )

    if hasattr(escola, '_codigos_orgaos_cache'):
        del escola._codigos_orgaos_cache
    return admin_user, dp_user, secr_user


def sincronizar_directores_pedagogicos(escola, daps):
    """Cria/actualiza as contas DAP (1 por entrada; 2 só no 1.º e 2.º Ciclos) e guarda o âmbito de cada uma."""
    from common.utils.codigo_utilizador import gerar_codigo_utilizador
    if not daps:
        return
    slug_cod = (escola.codigo_escola or '').strip().lower() or str(escola.id)[:8].lower()
    anteriores = [d for d in (escola.directores_pedagogicos or []) if isinstance(d, dict)]
    por_ciclo = {d.get('ciclo'): str(d.get('usuario_id')) for d in anteriores if d.get('usuario_id')}
    contas = list(Usuario.objects.filter(escola=escola, role='DAP').order_by('date_joined'))
    usados, resultado = set(), []
    for i, d in enumerate(daps):
        user = next((u for u in contas if str(u.id) == por_ciclo.get(d['ciclo']) and u.id not in usados), None)
        if not user:
            user = next((u for u in contas if u.id not in usados), None)
        rotulo = f"{d['ciclo']}.º Ciclo" if d['ciclo'] else 'Direcção Pedagógica'
        nome = d['nome'] or (user.nome if user else f"Director Pedagógico {rotulo} ({escola.nome})")
        if not user:
            codigo = gerar_codigo_utilizador(escola, prefixo='DP')
            email = f"dp{i + 1}.{slug_cod}@sige.edu.mz"
            if Usuario.objects.filter(email__iexact=email).exists():
                email = f"dp{i + 1}.{slug_cod}.{str(escola.id)[:4]}@sige.edu.mz"
            user = Usuario.objects.create_user(
                email=email, password=codigo, nome=nome, role='DAP', escola=escola,
                telefone='', codigo_acesso=codigo, senha_redefinida=False,
            )
            contas.append(user)
        elif d['nome'] and user.nome != nome:
            user.nome = nome
            user.save(update_fields=['nome'])
        usados.add(user.id)
        resultado.append({**d, 'nome': user.nome, 'usuario_id': str(user.id),
                          'codigo_acesso': user.codigo_acesso})
    # Conta de um Director que deixou de existir na configuração: fica sem acesso (não se apaga)
    ids_novos = {r['usuario_id'] for r in resultado}
    for d in anteriores:
        uid = str(d.get('usuario_id') or '')
        if uid and uid not in ids_novos:
            Usuario.objects.filter(id=uid, escola=escola, role='DAP').update(is_active=False)
    escola.directores_pedagogicos = resultado
    escola.dap_nome = resultado[0]['nome']
    escola.save(update_fields=['directores_pedagogicos', 'dap_nome', 'updated_at'])


def impacto_configuracao_academica(escola, cfg):
    """Mensagem de erro se a nova configuração retira classes já em uso (disciplinas, secções, turmas)."""
    from apps.disciplinas import plano as plano_curricular
    regime_mudou = cfg['regime_curricular'] != (escola.regime_curricular or 'CLASSES')
    if regime_mudou:
        alvo = list((escola.config_classes_exames or {}).keys())
    elif cfg['regime_curricular'] == 'CLASSES':
        alvo = categorias_escola.classes_a_retirar(escola, cfg['classes_autorizadas'])
    else:
        alvo = []
    for nome in alvo:
        uso = plano_curricular.uso_da_classe(escola, nome)
        if any(uso.values()):
            return (f"Não é possível retirar «{nome}»: tem {uso['disciplinas']} disciplina(s), "
                    f"{uso['areas']} área(s)/secção(ões) e {uso['turmas']} turma(s). Elimine-as primeiro.")
    return None


def aplicar_configuracao_academica(escola, cfg):
    """Grava categoria, regime, classes autorizadas e Directores Pedagógicos (só o Super Admin chama isto)."""
    if cfg is None:  # pedido sem categoria (clientes antigos): deduz-se da letra do tipo
        if not escola.categoria_escola:
            escola.categoria_escola = categorias_escola.categoria_de_tipo(escola.tipo_escola)
            escola.save(update_fields=['categoria_escola', 'updated_at'])
        return
    regime_mudou = cfg['regime_curricular'] != (escola.regime_curricular or 'CLASSES')
    escola.categoria_escola = cfg['categoria_escola']
    escola.regime_curricular = cfg['regime_curricular']
    escola.classes_autorizadas = cfg['classes_autorizadas']
    if regime_mudou:
        escola.config_classes_exames = {}
    escola.save(update_fields=['categoria_escola', 'regime_curricular', 'classes_autorizadas',
                               'config_classes_exames', 'updated_at'])
    categorias_escola.sincronizar_classes_escola(escola)
    sincronizar_directores_pedagogicos(escola, cfg['directores_pedagogicos'])


def configuracao_academica_do_pedido(escola, data):
    """Lê e valida a configuração académica enviada pelo Super Admin. Devolve (cfg|None, erro|None)."""
    cat = (data.get('categoria_escola') or '').strip().upper()
    if not cat:
        return None, None
    regime = data.get('regime_curricular') or (escola.regime_curricular if escola else 'CLASSES')
    classes = data.get('classes_autorizadas')
    if classes is None and escola:
        classes = escola.classes_autorizadas
    directores = data.get('directores_pedagogicos')
    if directores is None and escola:
        directores = escola.directores_pedagogicos
    cfg, erro = categorias_escola.validar_configuracao(cat, regime, classes, directores)
    if erro:
        return None, erro
    if escola:
        erro = impacto_configuracao_academica(escola, cfg)
    return cfg, erro


class GeografiaView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'success': True,
            'data': {
                'provincias': PROVINCIAS_MOCAMBIQUE,
                'codigosProvincias': CODIGOS_PROVINCIAS_MOCAMBIQUE,
                'distritos': DISTRITOS_POR_PROVINCIA,
                'tiposEscola': TIPOS_ESCOLA,
                'categoriasEscola': categorias_escola.catalogo(),
                'carreiras': CARREIRAS_DOCENTES,
                'tiposDocumento': TIPOS_DOCUMENTO,
                'anotacoes': ANOTACOES_STATUS,
                'comportamentos': COMPORTAMENTOS
            }
        })

class SaaSMetricsView(APIView):
    """Métricas do topo da página Escolas. Calculadas sobre o modelo de assinaturas SaaS (ver saas_metricas)."""
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        from .saas_metricas import calcular_metricas_saas
        payload = calcular_metricas_saas()
        return Response({
            'success': True,
            'data': payload,
            'metrics': payload
        })

class PlanoViewSet(viewsets.ModelViewSet):
    queryset = Plano.objects.all()
    serializer_class = PlanoSerializer
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        return Response({'success': True, 'data': PlanoSerializer(qs, many=True).data})

    @action(detail=True, methods=['put', 'patch'], url_path='preco')
    def preco(self, request, pk=None):
        plano = self.get_object()
        bruto = request.data.get('preco')
        if bruto is None or str(bruto).strip() == '':
            return Response({'success': False, 'message': 'Preço não fornecido.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            novo_preco = Decimal(str(bruto).strip().replace(',', '.'))
        except (InvalidOperation, ValueError):
            return Response({'success': False, 'message': 'Preço inválido: indique um valor numérico em MZN.'}, status=status.HTTP_400_BAD_REQUEST)
        if not novo_preco.is_finite() or novo_preco < 0 or novo_preco > Decimal('99999999.99'):
            return Response({'success': False, 'message': 'Preço inválido: deve estar entre 0 e 99 999 999,99 MZN.'}, status=status.HTTP_400_BAD_REQUEST)
        novo_preco = novo_preco.quantize(Decimal('0.01'))
        anterior = plano.preco
        plano.preco = novo_preco
        plano.save()
        from apps.accounts.audit import registrar_auditoria
        registrar_auditoria(
            usuario=request.user, escola=None, entidade='PLANO', acao='ALTERAR_PRECO', objeto_id=plano.id,
            descricao=f"SuperAdmin alterou o preço do plano {plano.nome}: {anterior} → {novo_preco} MZN.",
            antes={'preco': str(anterior)}, depois={'preco': str(novo_preco)},
            ip=EscolaViewSet._ip_pedido(request),
        )
        return Response({'success': True, 'data': PlanoSerializer(plano).data})

class PacoteViewSet(viewsets.ModelViewSet):
    """Pacotes de funcionalidades e preços (só SuperAdmin). Sem eliminação: desactivar em vez de apagar."""
    queryset = Pacote.objects.all()
    serializer_class = PacoteSerializer
    permission_classes = [IsAuthenticated, IsSuperAdmin]
    http_method_names = ['get', 'post', 'put', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return Pacote.objects.annotate(total_escolas_count=Count('escolas')).order_by('ordem', 'nome')

    def list(self, request, *args, **kwargs):
        return Response({
            'success': True,
            'data': PacoteSerializer(self.get_queryset(), many=True).data,
            'catalogo': [{'chave': c, 'rotulo': r, 'descricao': d} for c, r, d in CATALOGO_FUNCIONALIDADES],
            'periodos': list(PERIODOS_MESES.keys()),
        })

    CAMPOS_AUDITADOS = ('preco_mensal', 'limite_alunos', 'limite_professores', 'limites', 'funcionalidades', 'descontos', 'escaloes', 'recomendado', 'ativo')

    @staticmethod
    def _snapshot(pacote):
        return {
            'preco_mensal': float(pacote.preco_mensal), 'limite_alunos': pacote.limite_alunos,
            'limite_professores': pacote.limite_professores, 'limites': pacote.limites or [], 'funcionalidades': sorted(pacote.funcionalidades or []),
            'descontos': pacote.descontos or {}, 'escaloes': pacote.escaloes or [], 'recomendado': pacote.recomendado, 'ativo': pacote.ativo,
        }

    def update(self, request, *args, **kwargs):
        from apps.accounts.audit import registrar_auditoria
        kwargs['partial'] = True
        instancia = self.get_object()
        antes = self._snapshot(instancia)
        resp = super().update(request, *args, **kwargs)
        instancia.refresh_from_db()
        depois = self._snapshot(instancia)
        mudou = {k: (antes[k], depois[k]) for k in self.CAMPOS_AUDITADOS if antes[k] != depois[k]}
        if mudou:
            registrar_auditoria(
                usuario=request.user, escola=None, entidade='PACOTE', acao='ALTERAR', objeto_id=instancia.id,
                descricao=f"SuperAdmin alterou o pacote {instancia.nome}: {', '.join(mudou.keys())}.",
                antes={k: v[0] for k, v in mudou.items()}, depois={k: v[1] for k, v in mudou.items()},
                ip=EscolaViewSet._ip_pedido(request),
            )
        return Response({'success': True, 'data': resp.data})

    def create(self, request, *args, **kwargs):
        resp = super().create(request, *args, **kwargs)
        return Response({'success': True, 'data': resp.data}, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        """Elimina um pacote só se nenhuma escola o usar (senão as escolas ficariam sem pacote, com acesso total)."""
        from apps.accounts.audit import registrar_auditoria
        pacote = self.get_object()
        n = pacote.escolas.count()
        if n:
            return Response({'success': False, 'message': f'O pacote «{pacote.nome}» está a ser usado por {n} escola(s). '
                             'Mude-as para outro pacote antes de eliminar, ou desactive o pacote.'}, status=status.HTTP_409_CONFLICT)
        nome, pid = pacote.nome, pacote.id
        antes = self._snapshot(pacote)
        pacote.delete()
        registrar_auditoria(
            usuario=request.user, escola=None, entidade='PACOTE', acao='ELIMINAR', objeto_id=pid,
            descricao=f'SuperAdmin eliminou o pacote {nome}.', antes=antes, depois={}, ip=EscolaViewSet._ip_pedido(request),
        )
        return Response({'success': True})
    @action(detail=True, methods=['get'], url_path='simular')
    def simular(self, request, pk=None):
        """
        Simulador de mensalidade por escalões. Com `escola` (id) o nº de alunos activos é lido do sistema; o `alunos`
        indicado à mão só vale se a escola ainda não tiver alunos activos (ou se não se escolher escola).
        """
        from .pacotes import (alunos_a_facturar, escalao_para, mensal_por_escaloes, preco_periodo,
                              desconto_periodo, PERIODOS_MESES)
        pacote = self.get_object()
        if not pacote.escaloes:
            return Response({'success': False, 'message': 'Este plano não tem escalões definidos.'}, status=status.HTTP_400_BAD_REQUEST)
        manual = request.query_params.get('alunos')
        try:
            manual = int(manual) if manual not in (None, '') else None
            if manual is not None and manual < 0:
                raise ValueError
        except ValueError:
            return Response({'success': False, 'message': 'Número de alunos inválido.'}, status=status.HTTP_400_BAD_REQUEST)
        escola_id, escola_nome, activos = request.query_params.get('escola'), None, None
        if escola_id:
            escola = Escola.objects.filter(id=escola_id).first()
            if escola is None:
                return Response({'success': False, 'message': 'Escola não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
            escola_nome = escola.nome
            n, origem = alunos_a_facturar(escola, manual)
            activos = n if origem == 'automatico' else 0
        else:
            n, origem = (manual or 0), ('manual' if manual else 'sem_alunos')
        mensal = mensal_por_escaloes(pacote, n)
        esc = escalao_para(pacote, n)
        periodos = {p: {'meses': m, 'total': float(preco_periodo(mensal, m, desconto_periodo(pacote, p)))}
                    for p, m in PERIODOS_MESES.items()}
        return Response({'success': True, 'data': {
            'escola': escola_nome, 'alunos': n, 'origem': origem, 'alunos_activos_sistema': activos,
            'manual_ignorado': bool(escola_id and manual and origem == 'automatico'),
            'escalao': esc, 'mensal': float(mensal),
            'aplicado_minimo': bool(esc and Decimal(str(esc['preco_unidade'])) * n < Decimal(str(esc['minimo_mensal']))),
            'periodos': periodos,
        }})

    @action(detail=True, methods=['post'], url_path='impacto')
    def impacto(self, request, pk=None):
        """Pré-visualização (sem gravar) do efeito de alterar um pacote nas escolas que o usam."""
        pacote = self.get_object()
        d = request.data
        serializer = PacoteSerializer(pacote, data=d, partial=True)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data
        novo_preco = Decimal(str(v.get('preco_mensal', pacote.preco_mensal)))
        novas = set(v.get('funcionalidades', pacote.funcionalidades or []))
        antigas = set(pacote.funcionalidades or [])
        rotulos = {c: r for c, r, _ in CATALOGO_FUNCIONALIDADES}
        novo_la = v.get('limite_alunos', pacote.limite_alunos)
        novo_lp = v.get('limite_professores', pacote.limite_professores)

        escolas = Escola.objects.filter(pacote=pacote).annotate(
            n_alunos=Count('alunos', distinct=True), n_profs=Count('professores', distinct=True))
        total = escolas.count()
        facturadas = escolas.filter(facturar_por_pacote=True).count()
        acima = [e for e in escolas if e.n_alunos > novo_la or e.n_profs > novo_lp]
        return Response({'success': True, 'data': {
            'total_escolas': total,
            'escolas_facturadas_por_pacote': facturadas,
            'preco_mensal_anterior': float(pacote.preco_mensal),
            'preco_mensal_novo': float(novo_preco),
            'variacao_receita_mensal': float((novo_preco - pacote.preco_mensal) * facturadas),
            'funcionalidades_removidas': [rotulos.get(c, c) for c in sorted(antigas - novas)],
            'funcionalidades_adicionadas': [rotulos.get(c, c) for c in sorted(novas - antigas)],
            'escolas_acima_do_limite': [
                {'nome': e.nome, 'alunos': e.n_alunos, 'professores': e.n_profs} for e in acima[:5]],
            'total_acima_do_limite': len(acima),
        }})


class EscolaViewSet(viewsets.ModelViewSet):
    serializer_class = EscolaSerializer
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get_queryset(self):
        aluno_count_sq = Subquery(
            Aluno.objects.filter(escola=OuterRef('pk')).values('escola').annotate(c=Count('id')).values('c')[:1],
            output_field=IntegerField()
        )
        prof_count_sq = Subquery(
            Professor.objects.filter(escola=OuterRef('pk')).values('escola').annotate(c=Count('id')).values('c')[:1],
            output_field=IntegerField()
        )
        no_lixo = self.action in ('restaurar', 'eliminar_definitivo') or self.request.query_params.get('lixeira') == '1'
        base = Escola.todas.filter(eliminada_em__isnull=False) if no_lixo else Escola.objects.all()
        return base.select_related('plano', 'pacote').prefetch_related('assinaturas__plano', 'saas_assinaturas').annotate(
            total_alunos_count=functions.Coalesce(aluno_count_sq, 0),
            total_professores_count=functions.Coalesce(prof_count_sq, 0)
        ).all()

    def get_serializer_class(self):
        if self.action == 'list':
            return EscolaListSerializer
        return EscolaSerializer

    def list(self, request, *args, **kwargs):
        # Validade vencida => EXPIRADA (inactiva, só visualização), mesmo que ninguém da escola tenha entrado.
        from .saas_services import expirar_contratos_vencidos
        expirar_contratos_vencidos()
        from .preco_alunos import reconciliar
        reconciliar()
        qs = self.get_queryset().select_related('preco_alunos')
        return Response({'success': True, 'data': EscolaListSerializer(qs, many=True).data})

    def retrieve(self, request, *args, **kwargs):
        escola = self.get_object()
        return Response({'success': True, 'data': EscolaSerializer(escola).data})

    def create(self, request, *args, **kwargs):
        data = request.data
        erro_senha = erro_senhas_cadastro(data)
        if erro_senha:
            return Response({'success': False, 'message': erro_senha}, status=status.HTTP_400_BAD_REQUEST)
        nome = (data.get('nome') or '').strip()
        nif_cnpj = (data.get('nif_cnpj') or data.get('nuit') or '').strip()
        email = (data.get('email') or '').strip().lower()

        if not nome or not nif_cnpj or not email:
            return Response({
                'success': False,
                'message': 'Campos obrigatórios: Nome da Instituição, NUIT e E-mail.'
            }, status=status.HTTP_400_BAD_REQUEST)

        if Escola.todas.filter(nif_cnpj__iexact=nif_cnpj).exists():
            return Response({
                'success': False,
                'message': f'Já existe uma instituição cadastrada com o NUIT {nif_cnpj}.'
            }, status=status.HTTP_400_BAD_REQUEST)

        if Escola.todas.filter(email__iexact=email).exists():
            return Response({
                'success': False,
                'message': f'Já existe uma instituição cadastrada com o E-mail {email}.'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Código manual (opcional, definido pelo Super Admin): valida formato e unicidade
        codigo_manual = (data.get('codigo_escola') or '').strip().upper()
        if codigo_manual:
            import re
            if not re.match(r'^\d{8}$', codigo_manual):
                return Response({
                    'success': False,
                    'message': 'Código da escola inválido. O código manual deve ter exactamente 8 dígitos numéricos.'
                }, status=status.HTTP_400_BAD_REQUEST)
            if Escola.todas.filter(codigo_escola__iexact=codigo_manual).exists():
                return Response({
                    'success': False,
                    'message': f'Já existe uma escola com o código {codigo_manual}.'
                }, status=status.HTTP_400_BAD_REQUEST)

        # Obter plano
        plano = None
        plano_id = data.get('plano_id') or data.get('plano')
        if plano_id:
            try:
                plano = Plano.objects.get(id=plano_id)
            except (Plano.DoesNotExist, ValueError):
                plano = None
        if not plano:
            plano = Plano.objects.filter(ativo=True).first()

        # Pacote de funcionalidades (por omissão: Pedagógico)
        pacote = None
        pacote_id = data.get('pacote_id') or data.get('pacote')
        if pacote_id:
            try:
                pacote = Pacote.objects.filter(id=pacote_id).first()
            except (ValueError, Exception):
                pacote = None
        if not pacote:
            pacote = Pacote.objects.filter(codigo='pedagogico', ativo=True).first()

        # Criar a Escola
        raw_logo = data.get('logo_url') or None
        is_b64_logo = bool(raw_logo and str(raw_logo).startswith('data:'))
        tipo_escola_in = data.get('tipo_escola') or ''
        director_nome_in = (data.get('director_nome') or data.get('adminNome') or '').strip()
        dap_nome_in = (data.get('dap_nome') or data.get('dapNome') or '').strip()
        cfg_acad, erro_acad = configuracao_academica_do_pedido(None, data)
        if erro_acad:
            return Response({'success': False, 'message': erro_acad}, status=status.HTTP_400_BAD_REQUEST)
        if cfg_acad:
            tipo_escola_in = cfg_acad['tipo_escola']
            if cfg_acad['directores_pedagogicos'] and cfg_acad['directores_pedagogicos'][0]['nome']:
                dap_nome_in = cfg_acad['directores_pedagogicos'][0]['nome']
        secr_nome_in = (data.get('chefe_secretaria_nome') or data.get('secretariaNome') or '').strip()

        escola = Escola.objects.create(
            nome=nome,
            nif_cnpj=nif_cnpj,
            email=email,
            telefone=data.get('telefone', '+258 '),
            provincia=data.get('provincia', 'Maputo Cidade'),
            distrito=data.get('distrito', 'KaMpfumo'),
            tipo_escola=tipo_escola_in,
            director_nome=director_nome_in,
            dap_nome=dap_nome_in,
            chefe_secretaria_nome=secr_nome_in,
            codigo_escola=(data.get('codigo_escola') or '').strip().upper() or None,
            plano=plano,
            pacote=pacote,
            # Escolas novas são facturadas pelo preço do pacote (contratos antigos mantêm o plano)
            facturar_por_pacote=bool(pacote),
            usar_emblema_nacional=data.get('usar_emblema_nacional', True),
            logo_url=None if is_b64_logo else raw_logo,
            logo_base64=raw_logo if is_b64_logo else (data.get('logo_base64') or None),
            status='ATIVA'
        )

        # Criar a Assinatura inicial
        valor_contrato = data.get('valor_contrato')
        # Com pacote, o valor do contrato é o preço do período do pacote (evita contradições com valores digitados)
        if pacote and plano:
            from .pacotes import PERIODOS_MESES, desconto_periodo, preco_periodo
            periodo = (plano.nome or '').strip().lower()
            if periodo in PERIODOS_MESES:
                valor_contrato = preco_periodo(pacote.preco_mensal, PERIODOS_MESES[periodo], desconto_periodo(pacote, periodo))
        if valor_contrato is None and plano:
            valor_contrato = plano.preco
        elif valor_contrato is None:
            valor_contrato = 0

        duracao_dias = plano.duracao_dias if plano else 30
        data_fim = timezone.now() + timedelta(days=duracao_dias)

        assinatura = AssinaturaEscola.objects.create(
            escola=escola,
            plano=plano or Plano.objects.first(),
            data_inicio=timezone.now(),
            data_fim=data_fim,
            valor=valor_contrato,
            status='ATIVA',
            metodo_pagamento='TRANSFERENCIA'
        )

        # Garantir as 3 Contas Institucionais (GD, DP, SECR)
        admin_user, dp_user, secr_user = garantir_contas_institucionais_escola(escola, data)
        aplicar_configuracao_academica(escola, cfg_acad)

        return Response({
            'success': True,
            'message': f'Instituição cadastrada com sucesso! Código Oficial: {escola.codigo_escola}',
            'data': {
                'escola': EscolaSerializer(escola).data,
                'adminUser': {
                    'id': str(admin_user.id),
                    'nome': admin_user.nome,
                    'email': admin_user.email,
                    'codigo_acesso': admin_user.codigo_acesso,
                    'role': admin_user.role,
                } if admin_user else None,
                'dpUser': {
                    'id': str(dp_user.id),
                    'nome': dp_user.nome,
                    'email': dp_user.email,
                    'codigo_acesso': dp_user.codigo_acesso,
                    'role': dp_user.role,
                } if dp_user else None,
                'secretariaUser': {
                    'id': str(secr_user.id),
                    'nome': secr_user.nome,
                    'email': secr_user.email,
                    'codigo_acesso': secr_user.codigo_acesso,
                    'role': secr_user.role,
                } if secr_user else None,
            }
        }, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', True)
        escola = self.get_object()
        data = request.data.copy()
        erro_senha = erro_senhas_cadastro(data)
        if erro_senha:
            return Response({'success': False, 'message': erro_senha}, status=status.HTTP_400_BAD_REQUEST)

        # Categoria, regime, classes e Directores Pedagógicos: só o Super Admin, validados antes de gravar
        cfg_acad, erro_acad = configuracao_academica_do_pedido(escola, data)
        if erro_acad:
            return Response({'success': False, 'message': erro_acad}, status=status.HTTP_409_CONFLICT
                            if 'Não é possível retirar' in erro_acad else status.HTTP_400_BAD_REQUEST)
        if cfg_acad:
            data['tipo_escola'] = cfg_acad['tipo_escola']

        # Se mudou província, distrito ou tipo_escola e não enviou um novo codigo_escola manual diferente,
        # recalcular o prefixo do codigo_escola se necessário
        prov_nova = data.get('provincia', escola.provincia)
        dist_novo = data.get('distrito', escola.distrito)
        tipo_novo = data.get('tipo_escola', escola.tipo_escola)
        # Escolha do Super Admin: 'manter' | 'auto' (gerado pelo sistema) | 'manual' (definido por ele).
        # Sem 'codigo_modo' (clientes antigos) mantém-se o comportamento legado.
        modo_codigo = (data.get('codigo_modo') or '').strip().lower()
        data.pop('codigo_modo', None)
        geo_mudou = (prov_nova != escola.provincia or dist_novo != escola.distrito or tipo_novo != escola.tipo_escola)

        if modo_codigo == 'manual':
            import re
            codigo_manual = (data.get('codigo_escola') or '').strip().upper()
            if not re.match(r'^\d{8}$', codigo_manual):
                return Response({
                    'success': False,
                    'message': 'Código da escola inválido. O código manual deve ter exactamente 8 dígitos numéricos.'
                }, status=status.HTTP_400_BAD_REQUEST)
            if Escola.objects.filter(codigo_escola__iexact=codigo_manual).exclude(id=escola.id).exists():
                return Response({
                    'success': False,
                    'message': f'Já existe uma escola com o código {codigo_manual}.'
                }, status=status.HTTP_400_BAD_REQUEST)
            data['codigo_escola'] = codigo_manual
        elif modo_codigo == 'manter':
            data.pop('codigo_escola', None)
        elif modo_codigo == 'auto' or geo_mudou:
            from common.utils.geografia_mocambique import gerar_codigo_unico_escola
            data['codigo_escola'] = gerar_codigo_unico_escola(
                provincia=prov_nova,
                distrito=dist_novo,
                tipo_escola=tipo_novo,
                nome_escola=data.get('nome', escola.nome),
                exclude_escola_id=escola.id,
            )

        # Atualizar assinatura se data_fim ou dias_adicionais enviados
        data_fim = data.pop('data_fim', None) or data.pop('data_fim_assinatura', None)
        dias_adicionais = data.pop('dias_adicionais', None)

        ass = escola.assinaturas.order_by('-data_fim').first()
        if ass:
            if dias_adicionais:
                try:
                    ass.data_fim = ass.data_fim + timedelta(days=int(dias_adicionais))
                    ass.status = 'ATIVA'
                    escola.status = 'ATIVA'
                    ass.save()
                except Exception:
                    pass
            elif data_fim:
                try:
                    from datetime import datetime
                    if isinstance(data_fim, str) and len(data_fim) == 10:
                        ass.data_fim = timezone.make_aware(datetime.strptime(data_fim, '%Y-%m-%d'))
                    ass.status = 'ATIVA'
                    escola.status = 'ATIVA'
                    ass.save()
                except Exception:
                    pass

        serializer = self.get_serializer(escola, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        escola.refresh_from_db()
        garantir_contas_institucionais_escola(escola, data)
        aplicar_configuracao_academica(escola, cfg_acad)
        escola.refresh_from_db()

        return Response({
            'success': True,
            'message': 'Dados da escola e contrato actualizados com sucesso.',
            'data': EscolaSerializer(escola).data
        })

    @staticmethod
    def _ip_pedido(request):
        fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
        return (fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR')) or '127.0.0.1'

    @action(detail=True, methods=['post'], url_path='inspecao')
    def inspecao(self, request, pk=None):
        """Regista na auditoria o início/fim da inspeção (impersonação) de uma escola pelo SuperAdmin."""
        from apps.accounts.audit import registrar_auditoria
        escola = self.get_object()
        fase = str(request.data.get('fase', 'INICIO')).upper()
        if fase not in ('INICIO', 'FIM'):
            return Response({'success': False, 'message': "Campo 'fase' inválido (INICIO ou FIM)."},
                            status=status.HTTP_400_BAD_REQUEST)
        registrar_auditoria(
            usuario=request.user,
            escola=escola,
            entidade='ESCOLA',
            acao=f'INSPECAO_{fase}',
            objeto_id=escola.id,
            descricao=f"SuperAdmin {'entrou em' if fase == 'INICIO' else 'saiu de'} modo de inspeção na escola [{escola.codigo_escola or '-'}] {escola.nome}.",
            ip=self._ip_pedido(request),
        )
        return Response({'success': True, 'message': 'Inspeção registada na auditoria.'})

    RETENCAO_LIXEIRA_DIAS = 30

    @staticmethod
    def _confirmou_nome(request, escola):
        confirmar = str(request.data.get('confirmar_nome', '') if hasattr(request.data, 'get') else '').strip()
        return confirmar.casefold() == (escola.nome or '').strip().casefold()

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        """Eliminação REVERSÍVEL: a escola vai para a lixeira (oculta e bloqueada) e pode ser restaurada.
        Só é apagada de vez, após o período de retenção, por `eliminar-definitivo`."""
        escola = self.get_object()
        nome = escola.nome
        cod = escola.codigo_escola or ''

        # Confirmação reforçada: o SuperAdmin tem de digitar o nome exacto da escola.
        if not self._confirmou_nome(request, escola):
            return Response({
                'success': False,
                'message': 'Confirmação inválida: digite o nome exacto da escola para a eliminar.'
            }, status=status.HTTP_400_BAD_REQUEST)

        escola.status_antes_eliminacao = escola.status if escola.status != 'ELIMINADA' else ''
        escola.status = 'ELIMINADA'
        escola.eliminada_em = timezone.now()
        escola.eliminada_por = (request.user.nome or request.user.email)[:150]
        escola.save(update_fields=['status', 'status_antes_eliminacao', 'eliminada_em', 'eliminada_por'])

        from apps.accounts.audit import registrar_auditoria
        registrar_auditoria(
            usuario=request.user,
            escola=None,
            entidade='ESCOLA',
            acao='ELIMINAR',
            objeto_id=str(escola.id),
            descricao=f"SuperAdmin moveu para a lixeira a escola [{cod or '-'}] {nome} (restaurável durante {self.RETENCAO_LIXEIRA_DIAS} dias).",
            antes={'nome': nome, 'codigo_escola': cod, 'status': escola.status_antes_eliminacao},
            ip=self._ip_pedido(request),
        )
        identificador = f"[{cod}] {nome}" if cod else nome
        return Response({
            'success': True,
            'message': f'Instituição {identificador} movida para a lixeira. Pode restaurá-la durante {self.RETENCAO_LIXEIRA_DIAS} dias.'
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='restaurar')
    @transaction.atomic
    def restaurar(self, request, pk=None):
        escola = self.get_object()  # get_queryset devolve a lixeira para esta acção
        anterior = escola.status_antes_eliminacao or 'SUSPENSA'
        escola.eliminada_em = None
        escola.eliminada_por = ''
        escola.status = anterior if anterior != 'ELIMINADA' else 'SUSPENSA'
        escola.status_antes_eliminacao = ''
        escola.save(update_fields=['status', 'status_antes_eliminacao', 'eliminada_em', 'eliminada_por'])
        from apps.accounts.audit import registrar_auditoria
        registrar_auditoria(
            usuario=request.user, escola=escola, entidade='ESCOLA', acao='RESTAURAR', objeto_id=str(escola.id),
            descricao=f"SuperAdmin restaurou a escola [{escola.codigo_escola or '-'}] {escola.nome} da lixeira (estado: {escola.status}).",
            ip=self._ip_pedido(request),
        )
        return Response({'success': True, 'message': f'Instituição restaurada (estado: {escola.status}).',
                         'data': EscolaSerializer(escola).data})

    @action(detail=True, methods=['post'], url_path='eliminar-definitivo')
    @transaction.atomic
    def eliminar_definitivo(self, request, pk=None):
        """Apaga de vez uma escola que já esteja na lixeira há, pelo menos, o período de retenção. Irreversível."""
        escola = self.get_object()  # só encontra escolas na lixeira
        nome = escola.nome
        cod = escola.codigo_escola or ''
        if not self._confirmou_nome(request, escola):
            return Response({'success': False, 'message': 'Confirmação inválida: digite o nome exacto da escola.'},
                            status=status.HTTP_400_BAD_REQUEST)
        limite = escola.eliminada_em + timedelta(days=self.RETENCAO_LIXEIRA_DIAS)
        if timezone.now() < limite:
            return Response({
                'success': False,
                'message': f'A escola só pode ser apagada de vez a partir de {timezone.localtime(limite).strftime("%d/%m/%Y")} '
                           f'({self.RETENCAO_LIXEIRA_DIAS} dias na lixeira). Até lá pode restaurá-la.'
            }, status=status.HTTP_400_BAD_REQUEST)
        escola_id = str(escola.id)

        # Se existirem registos nas tabelas de gestão SaaS (assinaturas, logs, faturas),
        # limpar de forma controlada com autorização de sessão SuperAdmin para respeitar os triggers de integridade
        from .models import SaasAssinatura, SaasFatura, SaasPagamento, SaasLogAssinatura
        with connection.cursor() as cursor:
            try:
                if connection.vendor == 'postgresql':
                    cursor.execute("SET LOCAL sige.permitir_delecao_escola = 'true';")
            except Exception as e_sql:
                logger.warning(f"Aviso ao definir permissão de sessão: {e_sql}")

        try:
            SaasLogAssinatura.objects.filter(instituicao_id=escola.id).delete()
            SaasPagamento.objects.filter(instituicao_id=escola.id).delete()
            SaasFatura.objects.filter(instituicao_id=escola.id).delete()
            SaasAssinatura.objects.filter(instituicao_id=escola.id).delete()
        except Exception as e_del:
            logger.warning(f"Aviso ao limpar registos SaaS da escola {cod} ({escola.id}): {e_del}")

        escola.delete()
        # Registo global (escola=None) para sobreviver à eliminação em cascata dos logs da escola.
        from apps.accounts.audit import registrar_auditoria
        registrar_auditoria(
            usuario=request.user, escola=None, entidade='ESCOLA', acao='ELIMINAR_DEFINITIVO', objeto_id=escola_id,
            descricao=f"SuperAdmin eliminou definitivamente a escola [{cod or '-'}] {nome}.",
            antes={'nome': nome, 'codigo_escola': cod}, ip=self._ip_pedido(request),
        )
        identificador = f"[{cod}] {nome}" if cod else nome
        return Response({'success': True, 'message': f'Instituição {identificador} apagada definitivamente.'})
    @action(detail=True, methods=['post', 'patch'], url_path='toggle-status')
    def toggle_status(self, request, pk=None):
        escola = self.get_object()
        escola.status = 'SUSPENSA' if escola.status == 'ATIVA' else 'ATIVA'
        escola.save()
        return Response({
            'success': True,
            'message': f"Escola {escola.nome} alterada para status {escola.status}",
            'data': EscolaSerializer(escola).data
        })

    @action(detail=True, methods=['get'], url_path='comprovativo-contrato')
    def comprovativo_contrato(self, request, pk=None):
        escola = self.get_object()
        return Response({
            'success': True,
            'data': _montar_comprovativo_escola(escola)
        })

    @action(detail=True, methods=['get', 'post'], url_path='relatorio-cadastro')
    def relatorio_cadastro(self, request, pk=None):
        """PDF confidencial com os dados da escola e o código e a senha de cada conta da direcção (só Super Admin).

        GET  -> senhas iniciais (contas ainda no 1.º acesso); as já mudadas são irrecuperáveis.
        POST -> o corpo pode trazer as senhas escolhidas no cadastro (adminSenha, dapSenha, secretariaSenha):
                só se imprimem as que conferem com o hash gravado e nunca são guardadas nem registadas.
        """
        from django.http import HttpResponse
        from apps.accounts.audit import registrar_auditoria
        from .relatorio_cadastro_pdf import gerar_relatorio_cadastro_pdf

        escola = self.get_object()
        senhas = {}
        if request.method == 'POST' and isinstance(request.data, dict):
            senhas = {k: request.data.get(k) for k in ('adminSenha', 'dapSenha', 'secretariaSenha')}
        pdf = gerar_relatorio_cadastro_pdf(escola, senhas, emitido_por=request.user.nome or request.user.email)
        registrar_auditoria(
            usuario=request.user, escola=escola, entidade='ESCOLA', acao='RELATORIO_CADASTRO', objeto_id=escola.id,
            descricao=f"{request.user.nome or request.user.email} emitiu o relatório de cadastro (com credenciais) de {escola.nome}.",
            ip=self._ip_pedido(request),
        )
        nome = (escola.codigo_escola or str(escola.id)[:8]).replace('/', '-')
        resp = HttpResponse(pdf, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="Relatorio_Cadastro_{nome}.pdf"'
        resp['Cache-Control'] = 'no-store, private'       # contém credenciais: nunca fica em cache
        resp['Pragma'] = 'no-cache'
        return resp


def _montar_comprovativo_escola(escola):
    from apps.turmas.models import Turma
    assinatura = escola.assinaturas.order_by('-data_fim').first()
    plano = escola.plano or (assinatura.plano if assinatura else None)
    val_pago = float(assinatura.valor) if assinatura else (float(plano.preco) if plano else 0.0)
    return {
        'comprovativo_numero': f"CONT-{str(escola.id)[:8].upper()}-{timezone.now().year}",
        'status_atual': escola.status,
        'escola': {
            'id': str(escola.id),
            'nome': escola.nome,
            'codigo_escola': escola.codigo_escola,
            'tipo_escola': escola.tipo_escola,
            'nif_cnpj': escola.nif_cnpj,
            'distrito': escola.distrito,
            'provincia': escola.provincia,
            'email': escola.email,
            'telefone': escola.telefone or '+258',
            'status': escola.status,
        },
        'plano': {
            'nome': plano.nome if plano else 'Plano Básico',
            'preco': float(plano.preco) if plano else 0.0,
            'max_alunos': plano.max_alunos if plano else 1000,
            'max_professores': plano.max_professores if plano else 100,
        },
        'assinatura': {
            'data_inicio': assinatura.data_inicio if assinatura else escola.created_at,
            'data_fim': assinatura.data_fim if assinatura else timezone.now(),
            'valor': val_pago,
            'valor_pago': val_pago,
        },
        'estatisticas': {
            'total_alunos': Aluno.objects.filter(escola=escola).count(),
            'total_professores': Professor.objects.filter(escola=escola).count(),
            'total_turmas': Turma.objects.filter(escola=escola).count(),
        }
    }


class MinhaEscolaComprovativoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola vinculada ao usuário ou selecionada.'}, status=status.HTTP_404_NOT_FOUND)

        return Response({
            'success': True,
            'data': _montar_comprovativo_escola(escola)
        })



class VerificarExpiracoesView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request):
        agora = timezone.now()
        # Escolas cuja assinatura mais recente venceu
        expiradas = 0
        for escola in Escola.objects.filter(status='ATIVA'):
            ultima_assinatura = escola.assinaturas.order_by('-data_fim').first()
            if ultima_assinatura and ultima_assinatura.data_fim < agora:
                escola.status = 'EXPIRADA'
                escola.save()
                ultima_assinatura.status = 'EXPIRADA'
                ultima_assinatura.save()
                expiradas += 1

        return Response({
            'success': True,
            'message': f"Verificação concluída. {expiradas} escolas marcadas como expiradas.",
            'totalExpiradas': expiradas
        })

class EscolaAdminInfoView(APIView):
    permission_classes = [IsAuthenticated, IsEscolaAdmin, SoDireccao]

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)
        if not escola.codigo_escola:
            escola.save()
        garantir_contas_institucionais_escola(escola)
        return Response({'success': True, 'data': EscolaSerializer(escola).data})

    def put(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)

        data = request.data.copy()
        # Plano, pacote, estado, limites e bloqueio são do SaaS: só o Super Admin os altera (nunca a própria escola).
        if getattr(request.user, 'role', '') != 'SUPERADMIN' and not getattr(request.user, 'is_superuser', False):
            for campo in CAMPOS_SAAS_SO_SUPERADMIN:
                data.pop(campo, None)
            # O código identifica a escola entre todas: nunca é escolhido por ela (senão podia repetir o de outra).
            data.pop('codigo_escola', None)
        if 'email' in data and isinstance(data['email'], str):
            import re
            data['email'] = re.sub(r'\.+@', '@', data['email'].strip()).lower()
            if data['email'] == (escola.email or '').lower():
                data.pop('email', None)

        prov_nova = data.get('provincia', escola.provincia)
        dist_novo = data.get('distrito', escola.distrito)
        tipo_novo = data.get('tipo_escola', escola.tipo_escola)
        if (prov_nova != escola.provincia or dist_novo != escola.distrito or tipo_novo != escola.tipo_escola):
            from common.utils.geografia_mocambique import gerar_codigo_unico_escola
            if not data.get('codigo_escola') or data.get('codigo_escola') == escola.codigo_escola:
                data['codigo_escola'] = gerar_codigo_unico_escola(
                    provincia=prov_nova,
                    distrito=dist_novo,
                    tipo_escola=tipo_novo,
                    nome_escola=data.get('nome', escola.nome),
                    exclude_escola_id=escola.id,
                )

        serializer = EscolaSerializer(escola, data=data, partial=True)
        if serializer.is_valid():
            serializer.save()
            escola.refresh_from_db()
            garantir_contas_institucionais_escola(escola, data)
            return Response({'success': True, 'data': EscolaSerializer(escola).data})
        return Response({'success': False, 'errors': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

class PortalExportacaoView(APIView):
    """Direcção Pedagógica autoriza (Sim/Não) o aluno/encarregado a exportar PDF e escolhe quais documentos."""
    permission_classes = [IsAuthenticated, IsEscolaAdmin, DireccaoOuPedagogica]

    @staticmethod
    def _dados(escola):
        from apps.alunos.exportacao_portal import DOCUMENTOS, estado_exportacao
        autorizado, ids = estado_exportacao(escola)
        return {'pdf_autorizado': autorizado, 'documentos': ids, 'catalogo': DOCUMENTOS}

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'data': self._dados(escola)})

    def put(self, request):
        from apps.alunos.exportacao_portal import IDS_DOCUMENTOS
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        autorizado = request.data.get('pdf_autorizado')
        if not isinstance(autorizado, bool):
            return Response({'success': False, 'message': 'Indique Sim ou Não.'}, status=status.HTTP_400_BAD_REQUEST)
        docs = request.data.get('documentos') or []
        if not isinstance(docs, list) or any(d not in IDS_DOCUMENTOS for d in docs):
            return Response({'success': False, 'message': 'Lista de documentos inválida.'}, status=status.HTTP_400_BAD_REQUEST)
        escola.portal_exportacao_pdf = autorizado
        escola.portal_exportacao_documentos = list(dict.fromkeys(docs)) if autorizado else []
        escola.save(update_fields=['portal_exportacao_pdf', 'portal_exportacao_documentos'])
        return Response({'success': True, 'message': 'Autorização de exportação do portal actualizada.', 'data': self._dados(escola)})

    post = put


class ParametrosGeraisView(APIView):
    """Direcção da escola vê e altera os parâmetros gerais (prazos e limites antes fixos no código)."""
    permission_classes = [IsAuthenticated, IsEscolaAdmin, DireccaoOuPedagogica]

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        from .parametros_gerais import todos
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'data': todos(escola)})

    def put(self, request):
        from common.utils.tenant import get_tenant_escola
        from .parametros_gerais import todos, validar, ParametroInvalido
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            escola.parametros_gerais = validar(request.data)
        except ParametroInvalido as e:
            return Response({'success': False, 'message': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        escola.save(update_fields=['parametros_gerais'])
        return Response({'success': True, 'message': 'Parâmetros guardados.', 'data': todos(escola)})

    post = put


class ToggleNotasView(APIView):
    permission_classes = [IsAuthenticated, IsEscolaAdmin, DireccaoOuPedagogica]

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        
        pub = getattr(escola, 'publicacao_notas_trimestre', 'TODOS') or 'TODOS'
        modo = getattr(escola, 'modo_publicacao_notas', 'MANUAL') or 'MANUAL'
        res_pub, res_perm, res_modo, res_det = escola.resolver_publicacao_notas()

        return Response({
            'success': True,
            'data': {
                'permitir_visualizacao_notas': escola.permitir_visualizacao_notas,
                'publicacao_notas_trimestre': pub,
                'modo_publicacao_notas': modo,
                'data_inicio_pub_t1': escola.data_inicio_pub_t1,
                'data_fim_pub_t1': escola.data_fim_pub_t1,
                'data_inicio_pub_t2': escola.data_inicio_pub_t2,
                'data_fim_pub_t2': escola.data_fim_pub_t2,
                'data_inicio_pub_todos': escola.data_inicio_pub_todos,
                'data_fim_pub_todos': escola.data_fim_pub_todos,
                'resolvido': {
                    'publicacao': res_pub,
                    'permitir': res_perm,
                    'modo': res_modo,
                    'detalhe': res_det
                },
                'opcoes': [
                    {'id': '1_TRIMESTRE', 'nome': '1. I Trimestre (Apenas 1º Trimestre)', 'descricao': 'Apenas notas e médias do I Trimestre visíveis para os alunos.'},
                    {'id': '2_TRIMESTRE', 'nome': '2. I e II Trimestre (1º e 2º Trimestre)', 'descricao': 'Avaliações do I e II Trimestre ficam disponíveis para consulta.'},
                    {'id': 'TODOS', 'nome': '4. Todos os Trimestres (I, II e III)', 'descricao': 'Publicação completa de todas as notas do ano (I, II, III trimestres e Média Final).'},
                    {'id': 'NENHUM', 'nome': '5. Ocultar / Suspender Visualização', 'descricao': 'Suspender temporariamente a exibição de notas no portal (ex: para conselhos de notas).'}
                ]
            }
        })

    def post(self, request):
        return self._atualizar_visibilidade(request)

    def put(self, request):
        return self._atualizar_visibilidade(request)

    def _atualizar_visibilidade(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        data = request.data
        modo_pub = data.get('modo_publicacao_notas') or data.get('modo')
        if modo_pub:
            escola.modo_publicacao_notas = 'DATAS' if str(modo_pub).upper() == 'DATAS' else 'MANUAL'

        def parse_data(val):
            if not val:
                return None
            s = str(val).strip()
            if s == '' or s.lower() in ('none', 'null', 'infinito', 'infinite', 'visualizar por infinito'):
                return None
            return s

        # Atualizar datas de agendamento se fornecidas
        if 'data_inicio_pub_t1' in data:
            escola.data_inicio_pub_t1 = parse_data(data.get('data_inicio_pub_t1'))
        if 'data_fim_pub_t1' in data:
            escola.data_fim_pub_t1 = parse_data(data.get('data_fim_pub_t1'))
        if 'data_inicio_pub_t2' in data:
            escola.data_inicio_pub_t2 = parse_data(data.get('data_inicio_pub_t2'))
        if 'data_fim_pub_t2' in data:
            escola.data_fim_pub_t2 = parse_data(data.get('data_fim_pub_t2'))
        if 'data_inicio_pub_todos' in data:
            escola.data_inicio_pub_todos = parse_data(data.get('data_inicio_pub_todos'))
        if 'data_fim_pub_todos' in data:
            escola.data_fim_pub_todos = parse_data(data.get('data_fim_pub_todos'))

        pub_trimestre = data.get('publicacao_notas_trimestre') or data.get('trimestre') or data.get('periodo')
        permitir = data.get('permitir_visualizacao_notas')

        labels = {
            '1_TRIMESTRE': 'I Trimestre',
            '2_TRIMESTRE': 'I e II Trimestre',
            '3_TRIMESTRE': 'III Trimestre',
            'TODOS': 'Todos os Trimestres (I, II e III)',
            'NENHUM': 'Ocultar / Suspender Visualização'
        }

        if pub_trimestre is not None:
            pub_norm = str(pub_trimestre).upper()
            if pub_norm in ('1', 'T1', '1_TRIMESTRE', 'I'):
                escola.publicacao_notas_trimestre = '1_TRIMESTRE'
                escola.permitir_visualizacao_notas = True
            elif pub_norm in ('2', 'T2', '2_TRIMESTRE', 'II', '1_E_2', '1_E_2_TRIMESTRE'):
                escola.publicacao_notas_trimestre = '2_TRIMESTRE'
                escola.permitir_visualizacao_notas = True
            elif pub_norm in ('3', 'T3', '3_TRIMESTRE', 'III'):
                escola.publicacao_notas_trimestre = '3_TRIMESTRE'
                escola.permitir_visualizacao_notas = True
            elif pub_norm in ('TODOS', 'ALL', 'ANUAL', 'GERAL'):
                escola.publicacao_notas_trimestre = 'TODOS'
                escola.permitir_visualizacao_notas = True
            elif pub_norm in ('NENHUM', 'SUSPENSO', 'OCULTO', 'OFF'):
                escola.publicacao_notas_trimestre = 'NENHUM'
                escola.permitir_visualizacao_notas = False
            else:
                escola.publicacao_notas_trimestre = 'TODOS'
                escola.permitir_visualizacao_notas = True

        if permitir is not None:
            escola.permitir_visualizacao_notas = bool(permitir)
            if not escola.permitir_visualizacao_notas:
                escola.publicacao_notas_trimestre = 'NENHUM'
            elif escola.publicacao_notas_trimestre == 'NENHUM':
                escola.publicacao_notas_trimestre = 'TODOS'

        # Se chamada sem parâmetros (toggle legado)
        if pub_trimestre is None and permitir is None and not modo_pub and 'data_inicio_pub_t1' not in data:
            escola.permitir_visualizacao_notas = not escola.permitir_visualizacao_notas
            if not escola.permitir_visualizacao_notas:
                escola.publicacao_notas_trimestre = 'NENHUM'
            else:
                escola.publicacao_notas_trimestre = 'TODOS'

        escola.save()

        res_pub, res_perm, res_modo, res_det = escola.resolver_publicacao_notas()
        pub_atual = getattr(escola, 'publicacao_notas_trimestre', 'TODOS')
        label_texto = labels.get(pub_atual, pub_atual)
        if not escola.permitir_visualizacao_notas:
            label_texto = 'Ocultas / Suspensas'

        if res_modo == 'DATAS':
            msg = f"Publicação programada por datas activada. (Estado actual: {res_det.get('rotulo') if res_det else 'Activo'})"
        else:
            msg = f"Publicação manual actualizada para: {label_texto}."

        return Response({
            'success': True,
            'permitir_visualizacao_notas': escola.permitir_visualizacao_notas,
            'publicacao_notas_trimestre': escola.publicacao_notas_trimestre,
            'modo_publicacao_notas': escola.modo_publicacao_notas,
            'message': msg,
            'data': {
                'permitir_visualizacao_notas': escola.permitir_visualizacao_notas,
                'publicacao_notas_trimestre': escola.publicacao_notas_trimestre,
                'modo_publicacao_notas': escola.modo_publicacao_notas,
                'label': label_texto,
                'data_inicio_pub_t1': escola.data_inicio_pub_t1,
                'data_fim_pub_t1': escola.data_fim_pub_t1,
                'data_inicio_pub_t2': escola.data_inicio_pub_t2,
                'data_fim_pub_t2': escola.data_fim_pub_t2,
                'data_inicio_pub_todos': escola.data_inicio_pub_todos,
                'data_fim_pub_todos': escola.data_fim_pub_todos,
                'resolvido': {
                    'publicacao': res_pub,
                    'permitir': res_perm,
                    'modo': res_modo,
                    'detalhe': res_det
                }
            }
        })

# Sectores / portais do Cofre do Super Admin: id -> (rótulo, perfis). O filtro «sector» vem depois da escola.
SECTORES_COFRE = {
    'direccao': ('Direcção', ('ADMIN_ESCOLA', 'DIRECTOR_ESCOLA')),
    'pedagogico': ('Sector Pedagógico', ('DAP',)),
    'secretaria': ('Secretaria', ('CHEFE_SECRETARIA', 'SECRETARIA')),
    'financas': ('Finanças', ('FINANCEIRO',)),
    'professores': ('Portal do Professor', ('PROFESSOR',)),
    'alunos': ('Portal do Aluno', ('ALUNO',)),
    'encarregados': ('Portal do Encarregado', ('ENCARREGADO',)),
}
LIMITE_EXPORTACAO_COFRE = 10000


def _filtrar_cofre_super_admin(params):
    """Filtros em cascata do Cofre do Super Admin: Escola → Sector/Portal → pesquisa.

    Devolve ``(queryset, escola, rotulo_do_sector, termo, erro)``; ``erro`` vazio se tudo estiver bem."""
    qs = Usuario.objects.select_related('escola').order_by('-date_joined')
    escola = None
    escola_id = (params.get('escola') or '').strip()
    if escola_id:
        try:
            escola = Escola.objects.filter(id=uuid.UUID(escola_id)).first()
        except ValueError:
            return None, None, '', '', 'Escola inválida.'
        if not escola:
            return None, None, '', '', 'Escola não encontrada.'
        qs = qs.filter(escola=escola)
    sector = (params.get('sector') or '').strip()
    rotulo = ''
    if sector:
        if sector not in SECTORES_COFRE:
            return None, None, '', '', 'Sector ou portal inválido.'
        rotulo, perfis = SECTORES_COFRE[sector]
        qs = qs.filter(role__in=perfis)
    role = (params.get('role') or '').strip()
    if role:
        qs = qs.filter(role=role)
    termo = (params.get('q') or '').strip()
    if termo:
        qs = qs.filter(Q(nome__icontains=termo) | Q(email__icontains=termo) | Q(codigo_acesso__icontains=termo))
    return qs, escola, rotulo, termo, ''


def _auditar_consulta_cofre(request, escola, acao='CONSULTA_SENHAS', detalhe=''):
    from apps.accounts.audit import registrar_auditoria
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
    verbo = 'exportou as senhas do Cofre' if acao == 'EXPORTAR_SENHAS' else 'consultou as senhas do Cofre'
    registrar_auditoria(
        usuario=request.user, escola=escola, entidade='COFRE', acao=acao,
        descricao=f'{request.user.nome or request.user.email} {verbo}' + (f' da escola {escola.nome}' if escola else ' (pesquisa em todas as escolas)') + (f' — {detalhe}' if detalhe else '') + '.',
        ip=(fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR')) or '127.0.0.1')


class UsuariosCredenciaisView(APIView):
    # Os códigos de acesso (que são a senha inicial) só se consultam na Direcção; a secretaria redefine senhas, não as lê.
    permission_classes = [IsAuthenticated, IsEscolaAdmin, PorPerfil]
    perfis_leitura = frozenset()  # só a Direcção (e o Super Admin)

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        from common.utils.senha_inicial import e_direccao, regra_senha_inicial, senha_inicial_efectiva, senhas_em_lote
        escola = get_tenant_escola(request)
        eh_super_admin = getattr(request.user, 'role', '') == 'SUPERADMIN'
        # O Super Admin que traz filtros (ecrã do Cofre) usa sempre a vista filtrada, mesmo com uma escola seleccionada no painel.
        com_filtros = eh_super_admin and any(k in request.query_params for k in ('escola', 'sector', 'q', 'pagina', 'tamanho', 'role'))
        if com_filtros or not escola:
            if eh_super_admin:
                # Visão do Super Admin, paginada no servidor, só depois de escolher a escola (Escola → Sector/Portal →
                # pesquisa) ou de pesquisar por código, nome ou e-mail: nunca a lista de todos os utilizadores de uma vez.
                qs, esc, _rotulo, termo, erro = _filtrar_cofre_super_admin(request.query_params)
                if erro:
                    return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
                try:
                    tamanho = max(1, min(int(request.query_params.get('tamanho', 25)), 100))
                    pagina = max(1, int(request.query_params.get('pagina', 1)))
                except (TypeError, ValueError):
                    tamanho, pagina = 25, 1
                if not esc and len(termo) < 3:
                    return Response({'success': True, 'data': [], 'exige_filtro': True,
                                     'meta': {'total': 0, 'pagina': 1, 'paginas': 1, 'tamanho': tamanho}})
                total = qs.count()
                paginas = max(1, -(-total // tamanho))
                pagina = min(pagina, paginas)
                usuarios = list(qs[(pagina - 1) * tamanho: pagina * tamanho])
                dados = UsuarioSerializer(usuarios, many=True).data
                senhas = senhas_em_lote(usuarios)
                for item, u in zip(dados, usuarios):
                    # O Super Admin vê a senha inicial de TODOS os perfis e escolas e a senha actual escolhida
                    # (para recuperar quem a esquecer); depois de a mudar, a senha inicial deixa de existir.
                    item['senha_inicial'] = '' if u.senha_redefinida else senha_inicial_efectiva(u)
                    item['regra_senha_inicial'] = '' if u.senha_redefinida else regra_senha_inicial(u, consultar=False)
                    item['senha_actual'] = senhas.get(u.id, ('', ''))[0]
                _auditar_consulta_cofre(request, esc)
                return Response({
                    'success': True,
                    'data': dados,
                    'meta': {'total': total, 'pagina': pagina, 'paginas': paginas, 'tamanho': tamanho},
                })
            return Response({'success': True, 'data': []})
        try:
            garantir_contas_institucionais_escola(escola)
        except Exception as e:
            logger.warning(f"Erro ao sincronizar contas institucionais da escola {escola}: {e}")
        usuarios = list(Usuario.objects.filter(escola=escola).order_by('-date_joined'))
        dados = UsuarioSerializer(usuarios, many=True).data
        ver_tudo = getattr(request.user, 'role', '') == 'SUPERADMIN'      # o Super Admin vê todas; a Direcção só as da Direcção
        senhas = senhas_em_lote(usuarios) if ver_tudo else {}
        # A Direcção entrega a senha inicial (aleatória) às contas da Direcção que ainda não entraram; a secretaria não chega aqui.
        for item, u in zip(dados, usuarios):
            item['senha_inicial'] = senha_inicial_efectiva(u) if (not u.senha_redefinida and (ver_tudo or e_direccao(u))) else ''
            item['regra_senha_inicial'] = '' if u.senha_redefinida else regra_senha_inicial(u, consultar=False)
            if ver_tudo:
                item['senha_actual'] = senhas.get(u.id, ('', ''))[0]
        if ver_tudo:
            _auditar_consulta_cofre(request, escola)
        return Response({
            'success': True,
            'data': dados
        })


class UsuariosCredenciaisExportarView(APIView):
    """Exporta o Cofre do Super Admin em PDF ou Excel com os mesmos filtros do ecrã (escola obrigatória → sector/portal → pesquisa)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.http import HttpResponse
        from apps.documentos.services import cofre_docs
        from apps.documentos.services.pdf_service import DocumentoSemLogoError
        from common.utils.senha_inicial import senhas_em_lote

        if getattr(request.user, 'role', '') != 'SUPERADMIN':
            return Response({'success': False, 'message': 'Só o Super Administrador exporta o Cofre.'}, status=status.HTTP_403_FORBIDDEN)
        formato = str(request.query_params.get('formato') or 'pdf').lower()
        if formato not in ('pdf', 'xlsx'):
            return Response({'success': False, 'message': 'Formato inválido: use pdf ou xlsx.'}, status=status.HTTP_400_BAD_REQUEST)
        qs, escola, rotulo, termo, erro = _filtrar_cofre_super_admin(request.query_params)
        if erro:
            return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
        if not escola:
            return Response({'success': False, 'message': 'Seleccione a escola para exportar.'}, status=status.HTTP_400_BAD_REQUEST)
        total = qs.count()
        if total > LIMITE_EXPORTACAO_COFRE:
            return Response({'success': False, 'message': f'Há {total} utilizadores: escolha um sector ou portal para exportar (máximo {LIMITE_EXPORTACAO_COFRE}).'},
                            status=status.HTTP_400_BAD_REQUEST)
        usuarios = list(qs.order_by('role', 'nome'))
        senhas = senhas_em_lote(usuarios)
        partes = [f'escola {escola.nome}', f'sector/portal {rotulo}' if rotulo else 'todos os sectores e portais']
        if termo:
            partes.append(f'pesquisa «{termo}»')
        try:
            if formato == 'pdf':
                conteudo = cofre_docs.gerar_cofre_pdf(escola, usuarios, senhas, '; '.join(partes))
                tipo = 'application/pdf'
            else:
                conteudo = cofre_docs.gerar_cofre_xlsx(escola, usuarios, senhas, '; '.join(partes))
                tipo = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        except DocumentoSemLogoError as e:
            return Response({'success': False, 'detail': str(e), 'message': str(e)}, status=status.HTTP_409_CONFLICT)
        _auditar_consulta_cofre(request, escola, acao='EXPORTAR_SENHAS', detalhe=f'{len(usuarios)} utilizador(es), {formato.upper()}, ' + (rotulo or 'todos os sectores'))
        nome = ''.join(c if c.isalnum() else '_' for c in f'Cofre_{escola.codigo_escola or escola.nome}_{rotulo or "Todos"}')[:70]
        resp = HttpResponse(conteudo, content_type=tipo)
        resp['Content-Disposition'] = f'attachment; filename="{nome}.{formato}"'
        resp['Cache-Control'] = 'no-store, private'      # contém senhas: nunca fica em cache
        resp['Pragma'] = 'no-cache'
        return resp

class AnoLectivoViewSet(viewsets.ModelViewSet):
    serializer_class = AnoLectivoSerializer
    permission_classes = [IsAuthenticated, PorPerfil]
    perfis_escrita = frozenset()  # só a Direcção

    def get_queryset(self):
        from common.utils.tenant import get_tenant_escola
        from .services import garantir_anos_lectivos_escola
        escola = get_tenant_escola(self.request)
        if not escola:
            return AnoLectivo.objects.none()
        garantir_anos_lectivos_escola(escola)
        return AnoLectivo.objects.filter(escola=escola).order_by('-ano')

    def list(self, request, *args, **kwargs):
        from common.utils.tenant import get_tenant_escola
        from .services import garantir_anos_lectivos_escola
        escola = get_tenant_escola(request)
        ano_atual = timezone.now().year

        if not escola:
            # Superadmin sem escola seleccionada: só anos reais de uso do sistema (a partir de 2026), nunca anos fictícios
            anos_padrao = [
                {'id': str(y), 'ano': str(y), 'descricao': f"Ano Lectivo de {y}", 'ativo': (y == ano_atual)}
                for y in range(ano_atual, 2025, -1)
            ]
            return Response({
                'success': True,
                'ano_ativo': str(ano_atual),
                'ano_atual': str(ano_atual),
                'data': anos_padrao
            })

        garantir_anos_lectivos_escola(escola)
        qs = AnoLectivo.objects.filter(escola=escola).order_by('-ano')
        serializer = AnoLectivoSerializer(qs, many=True)
        return Response({
            'success': True,
            'ano_ativo': escola.ano_letivo_ativo or str(ano_atual),
            'ano_atual': str(ano_atual),
            'data': serializer.data
        })

    @action(detail=False, methods=['post'], url_path='definir-ativo')
    def definir_ativo(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)

        ano = request.data.get('ano')
        if not ano:
            return Response({'success': False, 'message': 'Ano lectivo não informado.'}, status=status.HTTP_400_BAD_REQUEST)

        ano = str(ano).strip()
        escola.ano_letivo_ativo = ano
        escola.save(update_fields=['ano_letivo_ativo', 'updated_at'])

        from .services import garantir_anos_lectivos_escola
        garantir_anos_lectivos_escola(escola)

        return Response({
            'success': True,
            'message': f'Ano Lectivo de {ano} definido como activo com sucesso.',
            'ano_ativo': ano
        })


class ClassesExamesConfigView(APIView):
    """
    Gestão do Regime Curricular da Instituição: Classes (1ª à 12ª) OU Níveis (Nível 1, Nível 2...),
    com definição mandatória do critério: "A Classe tem Exame: Sim ou Não" / "O Nível tem Exame: Sim ou Não".
    """
    permission_classes = [IsAuthenticated, DireccaoOuPedagogica]

    CLASSES_SNE_PADRAO = [
        ('1ª Classe', False),
        ('2ª Classe', False),
        ('3ª Classe', False),
        ('4ª Classe', False),
        ('5ª Classe', False),
        ('6ª Classe', False),
        ('7ª Classe', False),
        ('8ª Classe', False),
        ('9ª Classe', False),
        ('10ª Classe', True),
        ('11ª Classe', False),
        ('12ª Classe', True),
    ]

    NIVEIS_PADRAO = [
        ('Nível 1', False),
        ('Nível 2', False),
        ('Nível 3', True),
        ('Nível 4', False),
        ('Nível 5', True),
    ]

    @staticmethod
    def normalizar_nome_classe(nome_raw):
        """Normaliza nome de classe sem erro de regex com indicador ordinal."""
        if not nome_raw:
            return None
        import re
        texto = str(nome_raw).strip()
        # Verificar se contém número de 1 a 12
        m = re.search(r'(?<!\d)(1[0-2]|[1-9])(?!\d)', texto)
        if m:
            num = int(m.group(1))
            if 1 <= num <= 12:
                return f"{num}ª Classe"
        # Nomes descritivos livres limpos (ex: Pré-escolar, Creche, Alfabetização, etc.)
        limpo = ' '.join(texto.split())
        return limpo if len(limpo) >= 2 else None

    @staticmethod
    def normalizar_nome_nivel(nome_raw):
        """Normaliza nome de nível."""
        if not nome_raw:
            return None
        import re
        texto = str(nome_raw).strip()
        m = re.search(r'(?<!\d)(\d+)(?!\d)', texto)
        if m:
            num = int(m.group(1))
            if num >= 1:
                return f"Nível {num}"
        limpo = ' '.join(texto.split())
        return limpo if len(limpo) >= 2 else None

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)

        regime = getattr(escola, 'regime_curricular', 'CLASSES') or 'CLASSES'
        salvos = dict(escola.config_classes_exames or {})

        # Sem classes fictícias: se salvos estiver vazio, obter apenas classes REAIS de turmas ativas da escola
        if not salvos:
            from apps.turmas.models import Turma
            turmas_graus = list(
                Turma.objects.filter(escola=escola)
                .exclude(grau_ano__isnull=True)
                .exclude(grau_ano='')
                .values_list('grau_ano', flat=True)
                .distinct()
            )
            for g in turmas_graus:
                if not g:
                    continue
                g_str = str(g).strip()
                norm = self.normalizar_nome_classe(g_str) if regime == 'CLASSES' else self.normalizar_nome_nivel(g_str)
                if norm:
                    tem_ex = ('10' in norm or '12' in norm) if regime == 'CLASSES' else ('3' in norm or '5' in norm)
                    salvos[norm] = tem_ex
            if salvos:
                escola.config_classes_exames = salvos
                escola.save(update_fields=['config_classes_exames', 'updated_at'])

        resultado = []
        def sort_key(item_nome):
            import re
            m = re.search(r'\d+', item_nome)
            return (0, int(m.group(0))) if m else (1, item_nome.lower())

        for nome, tem_exame in sorted(salvos.items(), key=lambda x: sort_key(x[0])):
            resultado.append({
                'nome': nome,
                'tem_exame': bool(tem_exame),
                'tipo': 'CLASSE' if regime == 'CLASSES' else 'NIVEL'
            })

        return Response({
            'success': True,
            'regime': regime,
            'data': resultado,
            'classes_permitidas': (list(escola.classes_autorizadas) if escola.classes_autorizadas and regime == 'CLASSES'
                                   else [c[0] for c in self.CLASSES_SNE_PADRAO]),
            'categoria_escola': escola.categoria_escola,
            'niveis_permitidos': [f'Nível {i}' for i in range(1, 11)],
            'config_raw': salvos
        })

    def post(self, request):
        return self.put(request)

    def put(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)

        data = request.data
        # O regime (Classes/Níveis), a categoria e as classes autorizadas são definidos só pelo Super Admin:
        # um pedido da escola para mudar o regime é ignorado e a resposta devolve o regime em vigor.
        regime_atual = getattr(escola, 'regime_curricular', 'CLASSES') or 'CLASSES'
        salvos = dict(escola.config_classes_exames or {})

        autorizadas = {categorias_escola.numero_classe(a) for a in (escola.classes_autorizadas or [])}
        restringir = regime_atual == 'CLASSES' and bool(autorizadas)

        def fora_do_ambito(nome):
            return restringir and categorias_escola.numero_classe(nome) not in autorizadas

        # Restaurar padrão oficial MEC / Regulamentar (apenas quando solicitado expressamente)
        if data.get('restaurar_padrao'):
            if regime_atual == 'CLASSES':
                salvos = {c[0]: c[1] for c in self.CLASSES_SNE_PADRAO if not fora_do_ambito(c[0])}
            else:
                salvos = {n[0]: n[1] for n in self.NIVEIS_PADRAO}

        # Limpar todas as classes/níveis
        if data.get('limpar_tudo'):
            salvos = {}

        # Remover item específico (eliminação)
        if data.get('remover_nome'):
            nome_rem = str(data.get('remover_nome')).strip()
            from apps.disciplinas import plano as plano_curricular
            uso = plano_curricular.uso_da_classe(escola, nome_rem)
            if any(uso.values()):
                return Response({
                    'success': False,
                    'message': (f"Não é possível remover '{nome_rem}': tem {uso['disciplinas']} disciplina(s), "
                                f"{uso['areas']} área(s)/secção(ões) e {uso['turmas']} turma(s). Elimine-as primeiro.")
                }, status=status.HTTP_409_CONFLICT)
            chaves_para_remover = [k for k in salvos if k.strip().lower() == nome_rem.lower()]
            for k in chaves_para_remover:
                salvos.pop(k, None)
            norm_c = self.normalizar_nome_classe(nome_rem)
            if norm_c:
                salvos.pop(norm_c, None)
            norm_n = self.normalizar_nome_nivel(nome_rem)
            if norm_n:
                salvos.pop(norm_n, None)

        # Edição de nome (se nome_antigo foi fornecido)
        if data.get('nome_antigo') and 'nome' in data:
            antigo = str(data['nome_antigo']).strip()
            chaves_para_remover = [k for k in salvos if k.strip().lower() == antigo.lower()]
            for k in chaves_para_remover:
                salvos.pop(k, None)

        # Adicionar / atualizar item único
        if 'nome' in data and not data.get('remover_nome'):
            nome_bruto = str(data['nome']).strip()

            if regime_atual == 'CLASSES':
                nome_normalizado = self.normalizar_nome_classe(nome_bruto) or nome_bruto
                if fora_do_ambito(nome_normalizado):
                    return Response({
                        'success': False,
                        'message': f"A classe «{nome_normalizado}» não está autorizada para esta escola. "
                                   f"Classes autorizadas pelo Super Administrador: {', '.join(escola.classes_autorizadas)}."
                    }, status=status.HTTP_403_FORBIDDEN)
                if 'tem_exame' in data:
                    tem_exame = bool(data.get('tem_exame'))
                else:
                    tem_exame = ('10' in nome_normalizado or '12' in nome_normalizado)
                salvos[nome_normalizado] = tem_exame
            else:
                nome_normalizado = self.normalizar_nome_nivel(nome_bruto) or nome_bruto
                if 'tem_exame' in data:
                    tem_exame = bool(data.get('tem_exame'))
                else:
                    tem_exame = False
                salvos[nome_normalizado] = tem_exame

        # Atualizações em lote (se fornecido)
        if 'classes' in data and isinstance(data['classes'], list):
            for item in data['classes']:
                if isinstance(item, dict) and 'nome' in item:
                    nb = str(item['nome']).strip()
                    te = bool(item.get('tem_exame', False))
                    norm = self.normalizar_nome_classe(nb) if regime_atual == 'CLASSES' else self.normalizar_nome_nivel(nb)
                    if fora_do_ambito(norm or nb):
                        continue
                    salvos[norm or nb] = te

        escola.config_classes_exames = salvos
        escola.save(update_fields=['config_classes_exames', 'updated_at'])
        from apps.disciplinas import plano as plano_curricular
        plano_curricular.normalizar_exames(escola)

        resultado = []
        def sort_key(item_nome):
            import re
            m = re.search(r'\d+', item_nome)
            return (0, int(m.group(0))) if m else (1, item_nome.lower())

        for nome, tem_exame in sorted(salvos.items(), key=lambda x: sort_key(x[0])):
            resultado.append({
                'nome': nome,
                'tem_exame': bool(tem_exame),
                'tipo': 'CLASSE' if regime_atual == 'CLASSES' else 'NIVEL'
            })

        return Response({
            'success': True,
            'message': 'Configuração guardada com sucesso.',
            'regime': regime_atual,
            'data': resultado,
            'config_raw': salvos
        })

