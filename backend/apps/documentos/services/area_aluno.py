"""Secção / Área de estudo do aluno, para constar em todos os documentos (boletim, declaração, certificado, recibo, ficha...)."""


def area_do_aluno(aluno):
    """Área/Secção do aluno: a dele, se específica; senão a da turma. Vazia quando está por definir."""
    from apps.alunos.area import especifica, exige_area
    turma = getattr(aluno, 'turma', None)
    propria = str(getattr(aluno, 'area', '') or '').strip()
    da_turma = str(getattr(turma, 'area', '') or '').strip() if turma else ''
    if especifica(propria):
        return propria
    if especifica(da_turma):
        return da_turma
    if exige_area(getattr(aluno, 'escola', None), getattr(aluno, 'classe', None)):
        return ''
    area = da_turma or propria
    return '' if area.lower() == 'none' else area


def sufixo_area(aluno, rotulo='Secção/Área'):
    """« · Secção/Área: X» (vazio quando o aluno não tem área registada)."""
    area = area_do_aluno(aluno)
    return f' · {rotulo}: {area}' if area else ''
