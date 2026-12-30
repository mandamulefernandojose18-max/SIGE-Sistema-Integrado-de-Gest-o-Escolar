---
name: dashboard-portais
description: Usar SEMPRE que se acrescentar, alterar, renomear, mover ou retirar uma funcionalidade, página, menu, perfil ou portal do SIGEIMA (MENUS_POR_PAINEL, pages/, js/modules/, rotas, novas APIs com dados próprios). Obriga a actualizar na mesma alteração o dashboard / Síntese de cada portal afectado. Regra inquebrável, verificada por teste que bloqueia o deploy.
---

# Dashboard de cada portal (ids internos: `sintese`)

Cada portal resume **todas** as suas funcionalidades. Uma funcionalidade sem lugar na síntese está incompleta.

## Onde está

| O quê | Ficheiro |
|---|---|
| Menus de cada portal (fonte das páginas) | `frontend/js/app.js` → `MENUS_POR_PAINEL` |
| Cartões, «Merece atenção», impressão | `frontend/js/sigeima-sintese.js` |
| Página dos portais sem dashboard próprio | `frontend/pages/painel-escola/sintese.html` |
| Indicadores reais por página | `backend/apps/dashboard/sintese.py` → `PORTAIS` e `INDICADORES` |
| Gráficos por portal | `backend/apps/dashboard/graficos.py` |
| Super Admin: detalhe por instituição (utilizadores, assinatura, pagamentos) | `backend/apps/dashboard/escola.py` |
| Verificação obrigatória | `backend/tests/test_sintese_portais.py` |

## Passos (na mesma alteração da funcionalidade)

1. **Página nova no menu:** acrescentar o id em `PORTAIS` para cada portal que a mostra e escrever o indicador em
   `INDICADORES`. O cartão aparece sozinho no ecrã; os números não.
- **Gráficos:** funcionalidade com distribuição ou evolução própria ganha (ou actualiza) um gráfico em
  `backend/apps/dashboard/graficos.py` (categorias limitadas; finanças só para Direcção e Finanças) e um teste.

2. **Página alterada** (novo estado, novo fluxo, nova pendência): rever o indicador. O que passa a pedir acção usa
   `v(rótulo, n, 'alerta')` para entrar em «Merece atenção».
3. **Página retirada ou renomeada:** retirar ou renomear em `PORTAIS` e `INDICADORES`.
4. **Portal ou perfil novo:** entrada em `PORTAIS`, `PAINEL_POR_ROLE` e `sintese` (ou `dashboard`) no menu.
5. **Menus:** alterar só por blocos de topo `[...].forEach(...)` — é o que o teste consegue ler.
6. Correr e deixar verde:

```powershell
cd D:\SIGEIMA\backend
.\venv\Scripts\python.exe -m pytest tests/test_sintese_portais.py -q
```

## Regras dos indicadores

- Só registos reais. Sem dados, mostra 0 e «Sem registos»; nunca inventar, estimar nem preencher de exemplo.
- Sempre pela escola do utilizador (`Contexto.da_escola`); o docente só as suas turmas; o aluno e o encarregado só o
  próprio registo; finanças nunca ao docente nem ao Sector Pedagógico.
- Respeitar as publicações (notas por publicar não se contam no portal do aluno).
- Só contagens, somas e percentagens: nada de listas de alunos, turmas ou cadernetas (altura constante para qualquer n).
- Sem textos explicativos no painel: a explicação vai para o Assistente Virtual (`backend/apps/assistente/guias.py`).
- Portal do aluno: uma rota nova que ele precise de ler tem de estar em `common/permissions/portal.py`.
- Testar com token real (como o teste faz), para passar pelas barreiras de perfil e de plano.

## Antes de dar por concluído

- [ ] Teste da síntese verde (sem `falhas` em nenhum perfil).
- [ ] O número novo foi confirmado contra a página que resume (mesmos filtros de ano, estado e âmbito).
- [ ] `version.json` e documentação actualizados.
