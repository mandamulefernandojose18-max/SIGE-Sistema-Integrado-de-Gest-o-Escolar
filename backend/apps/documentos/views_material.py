"""Manuais, cartazes e documentação do sistema: descarga exclusiva do Super Administrador.

Os ficheiros estão em backend/material_portais/ (fora do frontend público) e são gerados por docs/manuais/.
"""
from pathlib import Path

from django.http import FileResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions.rbac import IsSuperAdmin

PASTA = Path(__file__).resolve().parents[2] / 'material_portais'

# pasta -> nome no ecrã (a ordem é a da lista)
GRUPOS = {
    'documentacao': 'Documentação completa do sistema',
    'direccao': 'Portal da Direcção',
    'pedagogico': 'Portal Pedagógico',
    'secretaria': 'Portal da Secretaria',
    'professor': 'Portal do Professor',
    'aluno': 'Portal do Aluno e Encarregado',
    'financeiro': 'Portal Financeiro',
    'superadmin_uso_interno': 'Portal do Super Administrador (uso interno)',
}
TIPOS = {
    '.pdf': 'application/pdf',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
}


def ficheiros():
    """Lista fechada do que pode ser descarregado: só o que existe nas pastas conhecidas."""
    saida = []
    for pasta, grupo in GRUPOS.items():
        for f in sorted((PASTA / pasta).glob('*')):
            if f.suffix.lower() not in TIPOS:
                continue
            nome = f.stem
            tipo = 'Cartaz' if nome.startswith('Cartaz') else 'Roteiro' if nome.startswith('Roteiro') else 'Documentação'
            saida.append({'id': f'{pasta}/{f.name}', 'grupo': grupo, 'tipo': tipo,
                          'formato': f.suffix[1:].upper(), 'ficheiro': f.name, 'tamanho': f.stat().st_size})
    return saida


class MaterialPortaisView(APIView):
    permission_classes = [IsSuperAdmin]

    @extend_schema(summary='Lista os manuais e a documentação (só Super Administrador)', responses={200: dict})
    def get(self, request):
        return Response({'success': True, 'data': ficheiros()})


class MaterialDescarregarView(APIView):
    permission_classes = [IsSuperAdmin]

    @extend_schema(summary='Descarrega um manual ou a documentação (só Super Administrador)',
                   parameters=[OpenApiParameter('id', str, required=True)], responses={200: bytes})
    def get(self, request):
        pedido = request.query_params.get('id', '')
        item = next((i for i in ficheiros() if i['id'] == pedido), None)
        if not item:
            return Response({'success': False, 'message': 'Documento não encontrado.'}, status=404)
        caminho = PASTA / item['id']
        return FileResponse(caminho.open('rb'), as_attachment=True, filename=item['ficheiro'],
                            content_type=TIPOS[caminho.suffix.lower()])
