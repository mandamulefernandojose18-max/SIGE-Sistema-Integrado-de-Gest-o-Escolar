"""Modelos de documentos (automático ou importado em Word/PDF) e Boletim de Matrícula."""
import base64

from django.http import HttpResponse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.audit import registrar_auditoria
from apps.certificados.carimbo import decidir_carimbo
from common.permissions.perfis import DIRECCAO, FINANCAS, SECRETARIA
from apps.alunos.inscricao import disciplinas_de_matricula
from common.utils.tenant import get_tenant_escola

from .models import ModeloDocumento
from .services import modelos_documento as motor
from .services.pdf_service import gerar_matricula_pdf

MIME = {'pdf': 'application/pdf',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}


def _perfil(request):
    return str(getattr(request.user, 'role', '') or '').upper()


def _pode_gerir(request, tipo):
    if getattr(request.user, 'is_superuser', False) or _perfil(request) in DIRECCAO | SECRETARIA:
        return True
    return tipo == 'RECIBO' and _perfil(request) in FINANCAS


def _escola_e_tipo(request, tipo, escrita=False):
    escola = get_tenant_escola(request)
    if not escola:
        raise PermissionDenied('Seleccione a instituição de ensino.')
    tipo = str(tipo).upper()
    if tipo not in motor.TIPOS:
        raise NotFound('Tipo de documento sem modelo.')
    if escrita and not _pode_gerir(request, tipo):
        raise PermissionDenied('O seu perfil não altera os modelos deste documento.')
    return escola, tipo


def modelo_activo(escola, tipo):
    """(bytes, formato) do modelo importado em uso pela escola, ou None (modelo automático)."""
    modelo = ModeloDocumento.objects.filter(escola=escola, tipo=tipo, activo=True).first()
    if not modelo:
        return None
    return base64.b64decode(modelo.conteudo_base64), modelo.formato


def gerar_com_modelo(modelo, tipo, valores, disciplinas=None, saida='pdf'):
    """Documento a partir do modelo importado; um problema no modelo é dito ao utilizador, nunca escondido."""
    try:
        return motor.gerar_de_modelo(modelo[0], modelo[1], tipo, valores, disciplinas, saida)
    except ValueError as erro:
        raise ValidationError({'message': str(erro)})


def _resumo(tipo, modelo, pode_gerir):
    dados = {'tipo': tipo, 'nome': motor.TIPOS[tipo], 'modo': 'AUTOMATICO', 'importado': None, 'pode_gerir': pode_gerir}
    if modelo:
        dados['modo'] = 'IMPORTADO' if modelo.activo else 'AUTOMATICO'
        dados['importado'] = {
            'nome_ficheiro': modelo.nome_ficheiro, 'formato': modelo.formato,
            'campos': motor.rotulos(tipo, modelo.campos_detectados),
            'actualizado_em': modelo.updated_at,
        }
    return dados


class ModelosDocumentoView(APIView):
    """GET: estado dos modelos da escola, documento a documento."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if _perfil(request) in ('ALUNO', 'ENCARREGADO'):
            raise PermissionDenied('Os modelos de documentos são geridos pela escola.')
        escola = get_tenant_escola(request)
        if not escola:
            raise PermissionDenied('Seleccione a instituição de ensino.')
        modelos ={m.tipo: m for m in ModeloDocumento.objects.filter(escola=escola).defer('conteudo_base64')}
        return Response({'success': True, 'data': [
            _resumo(t, modelos.get(t), _pode_gerir(request, t)) for t in motor.TIPOS]})


class ModeloDocumentoView(APIView):
    """POST importa (e activa) um modelo; PATCH alterna automático/importado; DELETE remove o importado."""
    permission_classes = [IsAuthenticated]

    def post(self, request, tipo):
        ficheiro = request.FILES.get('ficheiro')
        if not ficheiro:
            raise ValidationError({'message': 'Escolha o ficheiro Word (.docx) ou PDF do modelo.'})
        if ficheiro.size > motor.TAMANHO_MAXIMO:
            raise ValidationError({'message': 'O ficheiro ultrapassa 5 MB.'})
        dados = ficheiro.read()
        try:
            detectado = motor.detectar_tipo(dados)
            if str(tipo).upper() == 'AUTO':
                if not detectado:
                    raise ValueError('Não se percebe pelo título de que documento é este modelo. Escolha o documento.')
                tipo = detectado
            escola, tipo = _escola_e_tipo(request, tipo, escrita=True)
            formato, campos, desconhecidos, tem_tabela = motor.analisar(dados, tipo)
        except ValueError as erro:
            raise ValidationError({'message': str(erro)})
        modelo, _ = ModeloDocumento.objects.update_or_create(escola=escola, tipo=tipo, defaults={
            'nome_ficheiro': ficheiro.name[:255], 'formato': formato,
            'conteudo_base64': base64.b64encode(dados).decode('ascii'),
            'campos_detectados': campos, 'activo': True, 'criado_por': request.user,
        })
        registrar_auditoria(request.user, escola, 'MODELO_DOCUMENTO', 'IMPORTACAO', modelo.id,
                            f'Modelo de {motor.TIPOS[tipo]} importado: {modelo.nome_ficheiro}')
        resposta = _resumo(tipo, modelo, True)
        resposta.update({'nao_reconhecidos': desconhecidos, 'tabela_disciplinas': tem_tabela,
                         'titulo_sugere': motor.TIPOS[detectado] if detectado and detectado != tipo else ''})
        return Response({'success': True, 'data': resposta,
                         'message': f'Modelo importado: {len(campos)} campos reconhecidos.'}, status=201)

    def patch(self, request, tipo):
        escola, tipo = _escola_e_tipo(request, tipo, escrita=True)
        modelo = ModeloDocumento.objects.filter(escola=escola, tipo=tipo).first()
        if not modelo:
            raise NotFound('Ainda não há modelo importado para este documento.')
        modelo.activo = str(request.data.get('activo')).lower() in ('true', '1', 'sim')
        modelo.save(update_fields=['activo', 'updated_at'])
        registrar_auditoria(request.user, escola, 'MODELO_DOCUMENTO', 'ALTERACAO', modelo.id,
                            f'{motor.TIPOS[tipo]}: passa a usar o modelo {"importado" if modelo.activo else "automático"}')
        return Response({'success': True, 'data': _resumo(tipo, modelo, True)})

    def delete(self, request, tipo):
        escola, tipo = _escola_e_tipo(request, tipo, escrita=True)
        modelo = ModeloDocumento.objects.filter(escola=escola, tipo=tipo).first()
        if modelo:
            registrar_auditoria(request.user, escola, 'MODELO_DOCUMENTO', 'ELIMINACAO', modelo.id,
                                f'Modelo importado de {motor.TIPOS[tipo]} removido: {modelo.nome_ficheiro}')
            modelo.delete()
        return Response({'success': True, 'data': _resumo(tipo, None, True)})


def _anexo(conteudo, formato, nome):
    resposta = HttpResponse(conteudo, content_type=MIME[formato])
    from .views import _definir_content_disposition
    return _definir_content_disposition(resposta, nome)


class ModeloBaseView(APIView):
    """Word de partida com os marcadores, para a escola ajustar e importar."""
    permission_classes = [IsAuthenticated]

    def get(self, request, tipo):
        _, tipo = _escola_e_tipo(request, tipo, escrita=True)
        return _anexo(motor.modelo_base_docx(tipo), 'docx', f'Modelo base - {motor.TIPOS[tipo]}.docx')


class ModeloPrevisualizacaoView(APIView):
    """O modelo importado preenchido com o NOME de cada campo (sem dados de ninguém), para conferir as posições."""
    permission_classes = [IsAuthenticated]

    def get(self, request, tipo):
        escola, tipo = _escola_e_tipo(request, tipo, escrita=True)
        modelo = ModeloDocumento.objects.filter(escola=escola, tipo=tipo).first()
        if not modelo:
            raise NotFound('Ainda não há modelo importado para este documento.')
        valores = {c: f'«{r.replace(" (só por marcador)", "")}»' for c, r, _ in motor.campos_do_tipo(tipo)}
        dados = base64.b64decode(modelo.conteudo_base64)
        pdf = gerar_com_modelo((dados, modelo.formato), tipo, valores)
        return _anexo(pdf, 'pdf', f'Pre-visualizacao - {motor.TIPOS[tipo]}.pdf')


def documento_de_matricula(aluno, escola, saida='pdf'):
    """Boletim de Matrícula do aluno: pelo modelo importado da escola, ou o automático."""
    modelo = modelo_activo(escola, 'MATRICULA')
    if modelo:
        disciplinas = disciplinas_de_matricula(aluno, escola)
        return gerar_com_modelo(modelo, 'MATRICULA', motor.valores_do_aluno(aluno, escola), disciplinas, saida)
    return gerar_matricula_pdf(aluno, escola)


def _extras_de_notas(escola, media_global, resultado, codigo=''):
    media = '' if media_global in (None, '-') else str(media_global).replace('.', ',')
    extras = {'media_global': media, 'resultado': resultado if resultado not in (None, '-') else '',
              'director': getattr(escola, 'director_nome', ''), 'codigo_autenticidade': codigo}
    return {k: str(v) for k, v in extras.items() if v}


def _resultado_de(avaliacao):
    return avaliacao.get('resultado', '') if isinstance(avaliacao, dict) else str(avaliacao or '')


def _com_codigo(conteudo, saida, codigo):
    """O certificado leva sempre o código de autenticidade, mesmo que o modelo da escola não o preveja."""
    texto = f'Código de autenticidade: {codigo}'
    if saida == 'pdf':
        return motor.acrescentar_rodape_pdf(conteudo, texto)
    import io
    import docx
    documento = docx.Document(io.BytesIO(conteudo))
    documento.add_paragraph(texto)
    saida_docx = io.BytesIO()
    documento.save(saida_docx)
    return saida_docx.getvalue()


def documento_por_modelo(tipo, aluno, escola, saida='pdf', disciplinas=None, media_global=None, avaliacao=None,
                         codigo='', ano=None):
    """Ficha, declaração, certificado ou boletim de matrícula pelo modelo importado; None = gerar o automático."""
    modelo = modelo_activo(escola, tipo)
    if not modelo:
        return None
    valores = motor.valores_do_aluno(aluno, escola)
    if ano:
        valores['ano_lectivo'] = str(ano)
    if tipo in ('DECLARACAO', 'CERTIFICADO'):
        valores.update(_extras_de_notas(escola, media_global, _resultado_de(avaliacao), codigo))
    else:
        disciplinas = disciplinas_de_matricula(aluno, escola)
    conteudo = gerar_com_modelo(modelo, tipo, valores, disciplinas, saida)
    return _com_codigo(conteudo, saida, codigo) if codigo else conteudo


def recibo_por_modelo(pagamento, escola, saida='pdf'):
    """Só para pagamentos liquidados: a guia de cobrança (por pagar) é sempre a automática."""
    from apps.pagamentos.numeracao import esta_pago
    if not esta_pago(pagamento):
        return None
    modelo = modelo_activo(escola, 'RECIBO')
    if not modelo:
        return None
    return gerar_com_modelo(modelo, 'RECIBO', motor.valores_do_recibo(pagamento, escola), None, saida)


def lote_por_modelo(tipo, documentos, escola):
    """PDF de cada aluno de um lote pelo modelo importado (ou o boletim de matrícula); None = lote automático."""
    modelo = modelo_activo(escola, tipo) if tipo in motor.TIPOS else None
    if tipo == 'MATRICULA' and not modelo:
        return [gerar_matricula_pdf(d['_aluno_obj'], escola) for d in documentos]
    if not modelo:
        return None

    from apps.pagamentos.numeracao import esta_pago
    from .services.pdf_service import _codigo_cert_registado, gerar_recibo_pdf
    preenchidos, codigos, resultado = [], [], []
    for item in documentos:
        aluno, codigo = item['_aluno_obj'], ''
        disciplinas = item.get('_dados_disc') or []
        if tipo == 'RECIBO':
            pagamento = item['_pagamento_obj']
            if not esta_pago(pagamento):
                preenchidos.append(None)
                codigos.append('')
                resultado.append(gerar_recibo_pdf(pagamento, escola))
                continue
            valores = motor.valores_do_recibo(pagamento, escola)
        else:
            valores = motor.valores_do_aluno(aluno, escola)
            if tipo == 'CERTIFICADO':
                valores['ano_lectivo'] = str(item.get('anoConclusao') or valores['ano_lectivo'])
                codigo = item.get('codigoAutenticidade') or _codigo_cert_registado(escola, aluno) or ''
            if tipo in ('DECLARACAO', 'CERTIFICADO'):
                valores.update(_extras_de_notas(escola, item.get('mediaGlobal'), item.get('resultadoFinal'), codigo))
            else:
                disciplinas = disciplinas_de_matricula(aluno, escola)
        funcao = motor.preencher_docx if modelo[1] == 'docx' else motor.preencher_pdf
        try:
            preenchidos.append(funcao(modelo[0], tipo, valores, disciplinas)[0])
        except ValueError as erro:
            raise ValidationError({'message': str(erro)})
        codigos.append(codigo)
        resultado.append(None)

    a_converter = [p for p in preenchidos if p is not None]
    if modelo[1] == 'docx':   # um só arranque do LibreOffice para a turma inteira
        from apps.escudo.services import conversao
        try:
            a_converter = conversao.docxs_para_pdfs(a_converter)
        except ValueError as erro:
            raise ValidationError({'message': str(erro)})
    pdfs = iter(a_converter)
    for i, preenchido in enumerate(preenchidos):
        if preenchido is not None:
            pdf = next(pdfs)
            resultado[i] = motor.acrescentar_rodape_pdf(pdf, f'Código de autenticidade: {codigos[i]}') if codigos[i] else pdf
    return resultado


class MatriculaPDFView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, aluno_id):
        from .views import (_carimbar, _gerar_nome_documento_aluno, _obter_aluno_e_escola,
                            _obter_ano_letivo_documento, _registrar_log_impressao)
        aluno, escola = _obter_aluno_e_escola(request, aluno_id)
        com_carimbo = decidir_carimbo(request)
        pdf = documento_de_matricula(aluno, escola)
        _registrar_log_impressao(escola, request, 'MATRICULA', f'Emissão do Boletim de Matrícula de {aluno.nome}')
        nome = _gerar_nome_documento_aluno('Boletim de Matricula', aluno, _obter_ano_letivo_documento(aluno, escola), 'pdf')
        pdf = _carimbar(request, com_carimbo, pdf, 'pdf', escola, 'MATRICULA', aluno=aluno)
        return _anexo(pdf, 'pdf', nome)
