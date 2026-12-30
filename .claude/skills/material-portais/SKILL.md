---
name: material-portais
description: Usar SEMPRE, em TODA a actualização do SIGEIMA (funcionalidade, página, menu, perfil, API, regra de negócio, modelo de dados, infra-estrutura ou nova versão), antes do commit e do deploy, e também quando pedirem manuais, cartazes, roteiros ou documentação. Actualiza toda a documentação (docs/, PDF, Word, roteiros, cartazes, Assistente). Regra inquebrável, verificada por teste que bloqueia o deploy.
---

# Documentação sempre actualizada

Uma alteração só está pronta quando a documentação a descreve. `backend/tests/test_documentacao_actualizada.py`
falha se ficar atrasada, e o `sigeima-git-deploy.ps1` não publica.

## Em cada actualização (por esta ordem)

1. **Ver o que mudou** (`git diff`), e procurar em `docs/` o que isso torna falso: `grep` pelo nome da página, do
   endpoint, do modelo ou do valor antigo em **todos** os `.md`. Corrigir a frase antiga; não basta acrescentar no fim.
2. **Manuais por tema**, quando afectados: `DOCUMENTACAO_COMPLETA_DO_SISTEMA.md` (sempre), `README.md`,
   catálogo da API (endpoint), `DICIONARIO_DE_DADOS.md` (modelo/migração), `ARQUITETURA_E_SEGURANCA.md`
   (permissões, multi-tenant), `GUIA_DE_IMPLANTACAO_E_DEVOPS.md` (infra/deploy).
3. **Versão nova:** actualizar «Versão do Sistema» e o título, e escrever uma secção `## <o que é> (vX.Y.Z)` com o
   que mudou, para quem e onde se encontra.
4. **Página ou menu novo/mudado:** descrição em `docs/manuais/conteudo_portais.py` (`DESCRICOES`; destaques e
   tarefas do portal se mudarem). Skill `dashboard-portais` para a Síntese.
5. **Assistente Virtual:** `backend/apps/assistente/guias.py` e `modulos.py`.
6. **Gerar tudo, um só comando:**
   `backend\venv\Scripts\python.exe docs\manuais\actualizar_documentacao.py`
   (`--so-documentacao` se só o texto mudou).
7. **Conferir:** abrir os PDF afectados (nada cortado nem sobreposto) e correr
   `pytest tests/test_documentacao_actualizada.py tests/test_sintese_portais.py`.
8. **Comitar** `docs/` e `backend/material_portais/` **na mesma alteração** que o código.

Nunca «resolver» o teste mudando só o manifesto à mão ou retirando o teste.

## Regras do material

- Só o **Super Administrador** descarrega (página Manuais & Documentação, API `/api/v1/material-portais/`). Nunca pôr
  os ficheiros no frontend público nem abri-los a outro perfil.
- A correcção automática de provas é **só de escolha múltipla**; dizê-lo sempre que se falar dela.
- Sem dados fictícios: os ecrãs são captados do frontend real com uma API local vazia. Nunca endereços IP.
- Pasta partilhada por vários chats: comitar só os próprios ficheiros. Os ecrãs captam o que está na pasta, por isso
  gerar a partir de uma cópia limpa (`git worktree`) se houver trabalho alheio por publicar.

## Ficheiros

| Ficheiro | Para quê |
|---|---|
| `docs/manuais/actualizar_documentacao.py` | O comando único. |
| `docs/manuais/capturar_ecras.js` | Ecrãs de PC e telemóvel (`ecras/`, não se comitam). |
| `docs/manuais/conteudo_portais.py` | Textos e descrições por portal. |
| `docs/manuais/gerar_material.py` | Roteiros e cartazes (`backend/material_portais/<portal>/`). |
| `docs/manuais/gerar_documentacao.py` | Documentação em PDF e Word, com anexo tirado dos menus reais. |
| `docs/manuais/manifesto.py` | Estado (versão, texto, descrições, menus) que o teste compara. |