from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate
from .models import Usuario, LogAcesso

class UsuarioSerializer(serializers.ModelSerializer):
    escola_id = serializers.UUIDField(source='escola.id', read_only=True, allow_null=True)
    escola_nome = serializers.CharField(source='escola.nome', read_only=True, allow_null=True)
    escola_codigo = serializers.CharField(source='escola.codigo_escola', read_only=True, allow_null=True)
    ultimo_acesso = serializers.SerializerMethodField()
    ultimo_acesso_quem = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = [
            'id', 'nome', 'email', 'codigo_acesso', 'senha_redefinida', 'role', 'escola_id', 'escola_nome', 'escola_codigo',
            'ativo', 'telefone', 'avatar_url', 'aluno_id', 'professor_id', 'date_joined',
            'last_login', 'ultimo_acesso', 'ultimo_acesso_quem'
        ]
        read_only_fields = ['id', 'date_joined']

    def validate_telefone(self, value):
        if value:
            import re
            if re.search(r'[a-zA-Z\u00C0-\u017F]', str(value)):
                raise serializers.ValidationError("O telefone do utilizador não pode aceitar letras. Insira apenas números.")
        return value

    def get_ultimo_acesso(self, obj):
        if obj.last_login:
            return obj.last_login.isoformat()
        log = LogAcesso.objects.filter(usuario=obj, tipo='LOGIN_SUCESSO').order_by('-created_at').first()
        return log.created_at.isoformat() if log else None

    def get_ultimo_acesso_quem(self, obj):
        return obj.nome or obj.codigo_acesso or obj.username or obj.email


def _validar_senha_ou_codigo_inicial(u, pwd, codigo_extra=None) -> bool:
    """
    Valida a senha do utilizador:
    1) Aceita sempre a senha gravada no hash (seja a senha redefinida ou a inicial).
    2) Caso o utilizador ainda não tenha redefinido a senha (senha_redefinida=False),
       aceita também a senha inicial actual (aluno: data de nascimento dd.mm.aaaa; restantes: telefone;
       sem esse dado, o código oficial) e sincroniza o hash para manter consistência.
    """
    if not u or not pwd:
        return False
    pwd_str = str(pwd).strip()
    if u.check_password(pwd_str):
        return True

    # NÃO existe senha mestra: cada conta só aceita a sua própria senha (ou o código oficial no 1.º acesso).

    if not getattr(u, 'senha_redefinida', False):
        # 1.º acesso: aluno = data de nascimento (dd.mm.aaaa); restantes = telefone. Sem esse dado, o código.
        from common.utils.senha_inicial import confere_senha_inicial, senha_inicial_efectiva
        if confere_senha_inicial(u, pwd_str):
            u.set_password(senha_inicial_efectiva(u))
            u.save(update_fields=['password'])
            return True
    return False


class LoginSerializer(serializers.Serializer):
    email = serializers.CharField(required=False)
    usuario = serializers.CharField(required=False)
    username = serializers.CharField(required=False)
    codigo = serializers.CharField(required=False)
    password = serializers.CharField(write_only=True, required=False)
    senha = serializers.CharField(write_only=True, required=False)

    def validate(self, attrs):
        login_id = (
            attrs.get('email')
            or attrs.get('usuario')
            or attrs.get('username')
            or attrs.get('codigo')
            or ''
        ).strip()
        pwd = attrs.get('password') or attrs.get('senha')

        if not login_id:
            raise serializers.ValidationError('O código de acesso, e-mail ou nome de utilizador é obrigatório.')
        if not pwd:
            raise serializers.ValidationError('A palavra-passe é obrigatória.')

        # Permite autenticação tanto com username quanto com email
        user = authenticate(username=login_id, password=pwd)
        if not user:
            # Fallback para busca direta por email ou username case-insensitive
            u = Usuario.objects.filter(email__iexact=login_id).first()
            if not u:
                u = Usuario.objects.filter(username__iexact=login_id).first()
            if not u and '@sige.com' in login_id.lower():
                variante = login_id.replace('.@sige.com', '@sige.com') if '.@sige.com' in login_id.lower() else login_id.replace('@sige.com', '.@sige.com')
                u = Usuario.objects.filter(email__iexact=variante).first() or Usuario.objects.filter(username__iexact=variante).first()
            if u and _validar_senha_ou_codigo_inicial(u, pwd):
                user = u

        # O código PR... pertence a um Professor: o perfil/painel segue SEMPRE o cadastro
        # (Professor -> PROFESSOR), nunca a conta de outro perfil (ex.: Superadmin).
        if not user and '@' not in login_id:
            try:
                from apps.professores.models import Professor
                prof_obj = Professor.objects.select_related('escola').filter(codigo__iexact=login_id).first()
                if prof_obj:
                    u_prof = Usuario.objects.filter(professor_id=prof_obj.id, role='PROFESSOR').first()
                    if not u_prof:
                        # Autocura: se o código ficou preso a uma conta de outro perfil, solta-o
                        # e deixa o cadastro do professor criar/ligar a conta PROFESSOR correcta.
                        for errada in Usuario.objects.filter(codigo_acesso__iexact=prof_obj.codigo).exclude(role='PROFESSOR'):
                            Usuario.objects.filter(pk=errada.pk).update(codigo_acesso=None, professor_id=None)
                        prof_obj.save()
                        u_prof = Usuario.objects.filter(professor_id=prof_obj.id, role='PROFESSOR').first()
                    if u_prof and _validar_senha_ou_codigo_inicial(u_prof, pwd, codigo_extra=prof_obj.codigo):
                        user = u_prof
            except Exception:
                pass

        # Busca por Código de Acesso Oficial (GD..., DP..., SECR..., PR..., código do aluno, etc.)
        if not user:
            candidatos_cod = Usuario.objects.filter(codigo_acesso__iexact=login_id)
            for cand in candidatos_cod:
                if _validar_senha_ou_codigo_inicial(cand, pwd, codigo_extra=login_id):
                    user = cand
                    break

        # Busca direta no modelo Aluno pela matrícula/código caso a conta Usuario ainda não estivesse vinculada
        if not user and '@' not in login_id:
            try:
                from apps.alunos.models import Aluno
                aluno_obj = Aluno.objects.select_related('escola').filter(matricula__iexact=login_id).first()
                if aluno_obj:
                    u_aluno = Usuario.objects.filter(aluno_id=aluno_obj.id).first()
                    if not u_aluno:
                        aluno_obj.save()
                        u_aluno = Usuario.objects.filter(aluno_id=aluno_obj.id).first()
                    if u_aluno and _validar_senha_ou_codigo_inicial(u_aluno, pwd, codigo_extra=aluno_obj.matricula):
                        user = u_aluno
            except Exception:
                pass

        # Busca direta no modelo Professor pelo código fixo (escola-ano-sequencial-Luhn)
        if not user and '@' not in login_id:
            try:
                from apps.professores.models import Professor
                prof_obj = Professor.objects.select_related('escola').filter(codigo__iexact=login_id).first()
                if prof_obj:
                    u_prof = Usuario.objects.filter(professor_id=prof_obj.id, role='PROFESSOR').first()
                    if not u_prof:
                        prof_obj.save()
                        u_prof = Usuario.objects.filter(professor_id=prof_obj.id).first()
                    if u_prof and _validar_senha_ou_codigo_inicial(u_prof, pwd, codigo_extra=prof_obj.codigo):
                        user = u_prof
            except Exception:
                pass

        # Fallback para aliases de demonstração e variações comuns
        if not user:
            aliases = {
                'mandamule': 'mandamulefj@sigeima.com',
                'mandamulefj': 'mandamulefj@sigeima.com',
                'admin': 'admin.master@sige.com',
                'admin.master': 'admin.master@sige.com',
                'mandamulefj@sigeima.com': 'mandamulefj@sigeima.com',
                'mandamulefernandojose18': 'mandamulefernandojose18@gmail.com',
                'mandamulefernandojose18@gmail.com': 'mandamulefernandojose18@gmail.com',
                'antonio.costa@escola.edu.mz': 'costa@sige.com',
                'costa@sige.com': 'costa@sige.com',
                'joao.baptista@escola.edu.mz': 'baptista@sige.com',
                'baptista@sige.com': 'baptista@sige.com',
                'manuel.silva@escola.edu.mz': 'silva@sige.com',
                'silva@sige.com': 'silva@sige.com',
                'carlos.mandamule@escola.edu.mz': 'mandamule@sige.com',
                'mandamule@escola.edu.mz': 'mandamule@sige.com',
                'mandamule@sige.com': 'mandamule@sige.com',
            }
            alias_target = aliases.get(login_id.lower())
            if alias_target:
                u = Usuario.objects.filter(email__iexact=alias_target).first() or Usuario.objects.filter(username__iexact=alias_target).first()
                if u and _validar_senha_ou_codigo_inicial(u, pwd):
                    user = u

        if not user:
            raise serializers.ValidationError('Credenciais invalidas.')

        # Validação estrita do estado da conta do utilizador
        if not user.ativo or not user.is_active:
            raise serializers.ValidationError('Acesso bloqueado: A sua conta de utilizador encontra-se INACTIVA ou DESACTIVADA pelo Administrador da instituição.')

        # Validação estrita do estado da escola:
        # SÓ E SÓ O SUPER ADMIN DEVE TER ACESSO SEMPRE INDEPENDENTEMENTE DE A ESCOLA ESTAR OU NÃO ACTIVA.
        # Todos os outros perfis são rigorosamente bloqueados se a instituição não estiver ATIVA ou estiver bloqueada.
        # DOCENTE_PLANOS é uma conta da plataforma sem escola: a barreira de perfis limita-a aos planos de aula.
        if getattr(user, 'role', '') not in ('SUPERADMIN', 'DOCENTE_PLANOS'):
            escola = getattr(user, 'escola', None)
            if escola:
                status_escola = str(getattr(escola, 'status', '') or '').strip().upper()
                bloqueada = bool(getattr(escola, 'bloqueada_manualmente', False))

                from apps.tenants.saas_middleware import aplicar_expiracao_automatica, suspensao_em_modo_leitura
                from apps.tenants.assinatura_estado import mensagem_bloqueio
                # Validade vencida => a escola passa sozinha a EXPIRADA; expirada/restrita/suspensa entram, mas só a visualizar.
                aplicar_expiracao_automatica(escola)
                status_escola = str(getattr(escola, 'status', '') or '').strip().upper()
                if (status_escola != 'ATIVA' or bloqueada) and not suspensao_em_modo_leitura(escola):
                    try:
                        LogAcesso.objects.create(
                            escola=escola,
                            usuario=user,
                            tipo='ACESSO_BLOQUEADO_EXPIRADO'
                        )
                    except Exception:
                        pass

                    raise serializers.ValidationError(
                        mensagem_bloqueio(escola.nome, status_escola)
                    )
            else:
                raise serializers.ValidationError('Acesso bloqueado: O seu utilizador não está vinculado a nenhuma instituição de ensino.')

        refresh = RefreshToken.for_user(user)
        # Custom claims para conformidade com JWT do SIGEIMA
        refresh['role'] = user.role
        refresh['nome'] = user.nome
        refresh['codigo_acesso'] = user.codigo_acesso
        refresh['escola_id'] = str(user.escola_id) if user.escola_id else None

        return {
            'user': user,
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        }

class RedefinirSenhaSerializer(serializers.Serializer):
    nova_senha = serializers.CharField(min_length=8, write_only=True, required=False)
    novaSenha = serializers.CharField(min_length=8, write_only=True, required=False)
    repor_codigo = serializers.BooleanField(required=False, default=False)



from .models import LogAuditoria

class LogAuditoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = LogAuditoria
        fields = [
            'id', 'escola', 'usuario', 'usuario_nome', 'usuario_role',
            'entidade', 'acao', 'objeto_id', 'descricao',
            'detalhes_antes', 'detalhes_depois', 'ip', 'created_at'
        ]
