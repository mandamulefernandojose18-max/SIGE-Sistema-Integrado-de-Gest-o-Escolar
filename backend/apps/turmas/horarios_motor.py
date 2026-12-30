"""Motor de geração de horários (Python puro, sem acesso à base de dados).

Obrigatório: um professor, uma turma e uma sala só têm uma aula em cada instante (compara as horas reais, pelo que
turnos sobrepostos também contam); a indisponibilidade do professor é respeitada; aulas fixas nunca se movem.
Aulas duplas: uma unidade ocupa dois tempos seguidos do mesmo dia e nunca é partida, salvo se não houver forma
de a encaixar (fica então em duas aulas simples, assinaladas em `separada`).
Qualidade (penalizações): um bloco por disciplina em cada dia, sem «furos», sem dupla atravessada pelo intervalo
grande, Matemática/Português cedo, Educação Física fora das horas quentes.

Método: colocação das aulas mais difíceis primeiro, reparação por conflitos mínimos (desaloja e volta a colocar) e
melhoria final por trocas. Várias tentativas dentro do orçamento de tempo; fica a melhor.
"""
import random
import time
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    dia: int
    tempo: int
    inicio: int   # minutos desde a meia-noite
    fim: int
    n: int = 1       # tempos seguidos que ocupa (2 = aula dupla)
    pausa: int = 0   # intervalo, em minutos, a meio de uma dupla


@dataclass
class Aula:
    turma: str
    disciplina: str
    professor: str | None = None
    sala: str = ''
    nucleo: bool = False        # Matemática / Português: preferir cedo
    fisica: bool = False        # Educação Física: evitar as horas quentes
    fixa: bool = False
    anterior: Slot | None = None  # posição no horário actual (Actualizar mantém-na)
    slot: Slot | None = None
    tamanho: int = 1             # 2 = aula dupla
    separada: bool = False       # era uma dupla que não coube inteira


def tempos_de(s):
    return range(s.tempo, s.tempo + s.n)


def posicoes(slots, n):
    """Posições possíveis para uma aula de `n` tempos seguidos, a partir dos tempos simples da turma."""
    if n == 1:
        return list(slots)
    por = {(s.dia, s.tempo): s for s in slots}
    saida = []
    for s in slots:
        grupo = [por.get((s.dia, s.tempo + k)) for k in range(n)]
        if all(grupo):
            saida.append(Slot(s.dia, s.tempo, s.inicio, grupo[-1].fim, n,
                              max(b.inicio - a.fim for a, b in zip(grupo, grupo[1:]))))
    return saida


def sobrepoe(a, b):
    return a.dia == b.dia and a.inicio < b.fim and b.inicio < a.fim


class _Estado:
    def __init__(self, slots_turma, aulas, ocupacao_externa, indisponivel):
        self.slots = slots_turma                    # {turma: [Slot]}
        tamanhos = {a.tamanho for a in aulas} | {1}
        self.posicoes = {(t, n): posicoes(ss, n) for t, ss in slots_turma.items() for n in tamanhos}
        self.aulas = aulas
        self.externa = ocupacao_externa             # [(professor, sala, Slot)] de turmas que não se mexem
        self.indisponivel = indisponivel            # {(professor, dia, inicio)}
        self.da_turma = defaultdict(dict)           # turma -> {(dia, tempo): aula}
        self.do_prof = defaultdict(list)            # (prof, dia) -> [aula]
        self.da_sala = defaultdict(list)            # (sala, dia) -> [aula]
        self.disc_dia = defaultdict(int)            # (turma, disc, dia) -> n
        self.total_disc = defaultdict(int)
        for a in aulas:
            self.total_disc[(a.turma, a.disciplina)] += 1
        self._dias_livres = {}
        self.indisp = defaultdict(list)             # (professor, dia) -> [inicio]
        for p, d, i in indisponivel:
            self.indisp[(p, d)].append(i)
        self.ext_prof, self.ext_sala = defaultdict(list), defaultdict(list)
        for prof, sala, s in ocupacao_externa:
            if prof:
                self.ext_prof[(prof, s.dia)].append(s)
            if sala:
                self.ext_sala[(sala, s.dia)].append(s)

    def por(self, a, s):
        a.slot = s
        for t in tempos_de(s):
            self.da_turma[a.turma][(s.dia, t)] = a
        if a.professor:
            self.do_prof[(a.professor, s.dia)].append(a)
        if a.sala:
            self.da_sala[(a.sala, s.dia)].append(a)
        self.disc_dia[(a.turma, a.disciplina, s.dia)] += 1

    def tirar(self, a):
        s = a.slot
        for t in tempos_de(s):
            del self.da_turma[a.turma][(s.dia, t)]
        if a.professor:
            self.do_prof[(a.professor, s.dia)].remove(a)
        if a.sala:
            self.da_sala[(a.sala, s.dia)].remove(a)
        self.disc_dia[(a.turma, a.disciplina, s.dia)] -= 1
        a.slot = None

    def limite_dia(self, a):
        """Blocos da mesma disciplina por dia: um, salvo se os dias disponíveis não chegarem."""
        chave = (a.turma, a.disciplina)
        if chave not in self._dias_livres:
            self._dias_livres[chave] = len({s.dia for s in self.slots[a.turma] if not self.proibido(a, s)}) or 1
        return max(1, -(-self.total_disc[chave] // self._dias_livres[chave]))

    def unidades(self, turma):
        return list({id(o): o for o in self.da_turma[turma].values()}.values())

    def proibido(self, a, s):
        """Impedimentos que nenhum desalojamento resolve."""
        if a.professor:
            if any(s.inicio <= i < s.fim for i in self.indisp.get((a.professor, s.dia), ())):
                return True
            if any(sobrepoe(s, o) for o in self.ext_prof.get((a.professor, s.dia), ())):
                return True
        return bool(a.sala) and any(sobrepoe(s, o) for o in self.ext_sala.get((a.sala, s.dia), ()))

    def conflitos(self, a, s):
        """Aulas que teriam de sair para `a` ocupar `s`."""
        fora = []
        for t in tempos_de(s):
            atual = self.da_turma[a.turma].get((s.dia, t))
            if atual is not None and atual is not a and atual not in fora:
                fora.append(atual)
        if a.professor:
            fora += [o for o in self.do_prof.get((a.professor, s.dia), ()) if o is not a and o not in fora and sobrepoe(s, o.slot)]
        if a.sala:
            fora += [o for o in self.da_sala.get((a.sala, s.dia), ()) if o is not a and o not in fora and sobrepoe(s, o.slot)]
        excesso = self.disc_dia[(a.turma, a.disciplina, s.dia)] - self.limite_dia(a) + 1
        if excesso > 0:
            iguais = [o for o in self.unidades(a.turma)
                      if o.disciplina == a.disciplina and o.slot.dia == s.dia and o is not a]
            if not any(o in fora for o in iguais):
                fora += iguais[:excesso]
        return fora

    def custo(self, a, s):
        """Penalização de qualidade de colocar `a` (ainda fora da grelha) em `s`."""
        c = 0.0
        da = self.da_turma[a.turma]
        if any(d == s.dia and o.disciplina == a.disciplina and o is not a for (d, _), o in da.items()):
            c += 14
        if s.pausa > 10:
            c += 6  # dupla partida pelo intervalo grande
        # a turma enche o dia a partir do 1º tempo: tempos tardios custam, e um dia já cheio também
        c += s.tempo * 1.5 * s.n + sum(1 for d, _ in da if d == s.dia) * 0.8 * s.n
        if a.nucleo:
            c += max(0, s.tempo + s.n - 5) * 2
        if a.fisica and 600 <= s.inicio < 900:
            c += 10
        if a.professor:
            ocupados = [o.slot for o in self.do_prof.get((a.professor, s.dia), ()) if o is not a]
            if ocupados:
                distancia = min(max(0, o.inicio - s.fim, s.inicio - o.fim) for o in ocupados)
                c += max(0, distancia - 30) / 30        # «furo» do professor
            c += len(ocupados) * 0.3
        if a.anterior is not None and (a.anterior.dia, a.anterior.tempo) != (s.dia, s.tempo):
            c += 25
        return c


def _colocar(estado, fila, rng, limite_passos, fim):
    passos = 0
    tabu = {}
    melhor_falta, melhor = None, None
    while fila and passos < limite_passos:
        passos += 1
        if passos % 64 == 0 and time.monotonic() > fim:
            break
        a = fila.pop()
        livres, ocupados = [], []
        for s in estado.posicoes[(a.turma, a.tamanho)]:
            if estado.proibido(a, s):
                continue
            fora = estado.conflitos(a, s)
            if any(o.fixa for o in fora):
                continue
            if fora:
                if tabu.get((id(a), s.dia, s.tempo), 0) > passos:
                    continue
                peso = len(fora) * 100 + sum(40 for o in fora if o.anterior is not None and o.slot == o.anterior)
                ocupados.append((peso + estado.custo(a, s) + rng.random() * 8, s, fora))
            else:
                livres.append((estado.custo(a, s) + rng.random(), s))
        if livres:
            estado.por(a, min(livres, key=lambda x: x[0])[1])
        elif ocupados:
            _, s, fora = min(ocupados, key=lambda x: x[0])
            for o in fora:
                tabu[(id(o), o.slot.dia, o.slot.tempo)] = passos + 10 + rng.randrange(20)
                estado.tirar(o)
                fila.insert(rng.randrange(len(fila) + 1), o)
            estado.por(a, s)
        else:
            fila.insert(0, a)  # sem posição possível de momento
        falta = sum(1 for x in estado.aulas if x.slot is None)
        if melhor_falta is None or falta < melhor_falta:
            melhor_falta, melhor = falta, [x.slot for x in estado.aulas]
    if melhor is not None and sum(1 for x in estado.aulas if x.slot is None) > melhor_falta:
        for a in estado.aulas:
            if a.slot is not None and not a.fixa:
                estado.tirar(a)
        for a, s in zip(estado.aulas, melhor):
            if s is not None and a.slot is None:
                estado.por(a, s)


def _compactar(estado, fim):
    """Melhora por movimentos e trocas dentro da turma, sem nunca criar choques nem mover o que se quer manter."""
    moveis = [a for a in estado.aulas if a.slot is not None and not a.fixa and not (a.anterior and a.slot == a.anterior)]
    for _ in range(3):
        mudou = False
        for a in moveis:
            if time.monotonic() > fim:
                return
            origem = a.slot
            estado.tirar(a)
            melhor_custo, melhor = estado.custo(a, origem), (origem, None)
            for s in estado.posicoes[(a.turma, a.tamanho)]:
                if s == origem or estado.proibido(a, s):
                    continue
                fora = estado.conflitos(a, s)
                if not fora:
                    c = estado.custo(a, s)
                    if c < melhor_custo - 0.01:
                        melhor_custo, melhor = c, (s, None)
            estado.por(a, melhor[0])
            mudou = mudou or melhor[0] != origem
            # troca com outra aula da mesma turma
            for b in estado.unidades(a.turma):
                if b is a or b.tamanho != a.tamanho or b.fixa or (b.anterior and b.slot == b.anterior) or b.disciplina == a.disciplina:
                    continue
                sa, sb = a.slot, b.slot
                estado.tirar(a)
                estado.tirar(b)
                antes = estado.custo(a, sa)
                estado.por(a, sa)
                antes += estado.custo(b, sb)
                estado.tirar(a)
                valido = not estado.proibido(a, sb) and not estado.conflitos(a, sb)
                if valido:
                    depois = estado.custo(a, sb)
                    estado.por(a, sb)
                    valido = not estado.proibido(b, sa) and not estado.conflitos(b, sa)
                    if valido:
                        depois += estado.custo(b, sa)
                        valido = depois < antes - 0.5
                    if not valido:
                        estado.tirar(a)
                if valido:
                    estado.por(b, sa)
                    mudou = True
                else:
                    estado.por(a, sa)
                    estado.por(b, sb)
        if not mudou:
            return


def _separar_as_que_nao_cabem(slots_turma, aulas, ocupacao_externa, indisponivel, semente):
    """Último recurso: a dupla sem lugar passa a duas aulas simples (altera a lista `aulas`)."""
    fora = [a for a in aulas if a.slot is None and a.tamanho > 1]
    if not fora:
        return
    simples = []
    for a in fora:
        aulas.remove(a)
        simples += [Aula(turma=a.turma, disciplina=a.disciplina, professor=a.professor, sala=a.sala,
                         nucleo=a.nucleo, fisica=a.fisica, separada=True) for _ in range(a.tamanho)]
    estado = _Estado(slots_turma, aulas + simples, ocupacao_externa, indisponivel)
    for a in aulas:
        if a.slot is not None:
            estado.por(a, a.slot)
    fila = [a for a in aulas + simples if a.slot is None]
    aulas += simples
    _colocar(estado, fila, random.Random(semente), limite_passos=len(aulas) * 10 + 200, fim=time.monotonic() + 3)


def gerar(slots_turma, aulas, ocupacao_externa=(), indisponivel=frozenset(), segundos=20.0, semente=1):
    """Coloca as aulas (altera `a.slot`) e devolve as que ficaram por colocar.

    slots_turma: {turma: [Slot]}; aulas fixas trazem `anterior` preenchido com a posição a manter.
    """
    fim = time.monotonic() + segundos
    carga_prof = defaultdict(int)
    for a in aulas:
        if a.professor:
            carga_prof[a.professor] += 1
    carga_turma = defaultdict(int)
    for a in aulas:
        carga_turma[a.turma] += a.tamanho

    melhor, melhor_nota = None, None
    for tentativa in range(6):
        rng = random.Random(semente + tentativa)
        for a in aulas:
            a.slot = None
        estado = _Estado(slots_turma, aulas, ocupacao_externa, indisponivel)
        for a in aulas:
            if a.fixa and a.anterior is not None:
                estado.por(a, a.anterior)
        # Actualizar: primeiro repõe o que continua válido
        for a in aulas:
            s = a.anterior
            if a.slot is None and s is not None and not estado.proibido(a, s) and not estado.conflitos(a, s):
                estado.por(a, s)
        fila = [a for a in aulas if a.slot is None]
        rng.shuffle(fila)
        fila.sort(key=lambda a: (a.tamanho, carga_prof.get(a.professor, 0), carga_turma[a.turma]))  # pop() tira o mais difícil
        _colocar(estado, fila, rng, limite_passos=len(aulas) * 30 + 200, fim=min(fim, time.monotonic() + segundos / 3))
        _compactar(estado, fim)

        falta = sum(a.tamanho for a in aulas if a.slot is None)
        duplas_fora = sum(1 for a in aulas if a.slot is None and a.tamanho > 1)
        furos = 0
        for grelha in estado.da_turma.values():
            por_dia = defaultdict(list)
            for d, t in grelha:
                por_dia[d].append(t)
            furos += sum(max(ts) - len(ts) for ts in por_dia.values())
        nota = (falta, duplas_fora, furos)
        if melhor_nota is None or nota < melhor_nota:
            melhor_nota, melhor = nota, [a.slot for a in aulas]
        if nota == (0, 0, 0) or time.monotonic() > fim:
            break
    for a, s in zip(aulas, melhor or []):
        a.slot = s
    _separar_as_que_nao_cabem(slots_turma, aulas, ocupacao_externa, indisponivel, semente)
    return [a for a in aulas if a.slot is None]
