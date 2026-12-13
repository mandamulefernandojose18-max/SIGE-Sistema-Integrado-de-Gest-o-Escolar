"""Secção / Área de estudo do aluno, para constar em todos os documentos (boletim, declaração, certificado, recibo, ficha...)."""


def area_do_aluno(aluno):
    """Área/Secção do aluno: a da turma (a mais fiável) ou a da matrícula. Texto vazio se não houver."""
    turma = getattr(aluno, 'turma', None)
    area = (getattr(turma, 'area', '') or '') if turma else ''
    if not str(area).strip() or str(area).strip().lower() == 'none':
        area = getattr(aluno, 'area', '') or ''
    area = str(area).strip()
    return '' if area.lower() in ('', 'none') else area


def sufixo_area(aluno, rotulo='Secção/Área'):
    """« · Secção/Área: X» (vazio quando o aluno não tem área registada)."""
    area = area_do_aluno(aluno)
    return f' · {rotulo}: {area}' if area else ''
