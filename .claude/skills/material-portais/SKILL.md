---
name: material-portais
description: Usar SEMPRE que o utilizador pedir documentos, cartazes, manuais, roteiros ou material de divulgação/formação sobre o SIGE e os seus portais, ou quando um menu ou funcionalidade mudar e o material em docs/manuais/ tiver de ser actualizado. Gera roteiro rápido e cartaz A3 por portal, com simulação em computador e telemóvel.
---

# Material explicativo dos portais

Os PDF e o Word ficam em `backend/material_portais/` e **só o Super Administrador** os descarrega (página Manuais & Documentação, API `/api/v1/material-portais/`). Nunca os pôr no frontend público nem abri-los a outro perfil.

## Ficheiros (`docs/manuais/`)

| Ficheiro | Papel |
|---|---|
| `capturar_ecras.js` | Capta PC, telemóvel e menu de cada portal em `ecras/`, e a lista real de menus (`*_menu.json`). |
| `conteudo_portais.py` | Todos os textos: entrada, tarefas, problemas, destaques do cartaz, descrição de cada menu. |
| `gerar_material.py` | Desenha os PDF (`backend/material_portais/<portal>/`). |
| `gerar_documentacao.py` | `docs/DOCUMENTACAO_COMPLETA_DO_SISTEMA.md` em PDF e Word. |

## Passos

```powershell
node docs\manuais\capturar_ecras.js
```

```powershell
backend\venv\Scripts\python.exe docs\manuais\gerar_material.py
```

1. Capturar (aceita o nome de um portal como argumento, ex.: `professor`). Precisa do Edge e de Node 22+; os ficheiros de CDN precisam de Internet.
2. Actualizar `conteudo_portais.py`. Um menu novo sem descrição em `DESCRICOES` faz o gerador parar com `KeyError`: escrever a descrição.
3. Gerar (roteiros e cartazes; depois a documentação).
4. **Ver as páginas** (converter com `pymupdf` em imagens) antes de entregar: sem texto cortado, sem títulos soltos no fundo da página, sem páginas quase vazias, cartaz sem vazios.

## Regras

- Os textos saem dos guias do Assistente (`backend/apps/assistente/guias.py`) e dos ecrãs em `frontend/`. Não inventar passos, botões nem regras; confirmar no código o que houver em dúvida.
- **Correcção de provas:** dizer sempre que a correcção automática é **só de escolha múltipla** (na Folha de Resposta do sistema); nas perguntas abertas é o professor que atribui os pontos. Vale para cartaz, roteiro, tabela de menus e qualquer apresentação.
- Simulação: só com o frontend real e a API local vazia do `capturar_ecras.js`. Nunca usar produção, contas reais, palavras-passe nem dados fictícios. Dizer no documento que é uma simulação sem registos.
- PDF: cumprir `docs/REGRAS_EXCEL_E_PDF.md`. Endereço: apenas `https://sigesaas.duckdns.org/`; nunca IPs.
- O Super Administrador fica em `superadmin_uso_interno/` e não se distribui às escolas.
- O trabalho no material não muda o sistema: commit só dos ficheiros deste material (`git add docs/manuais backend/material_portais .claude/skills/material-portais`), nunca `git add .`, porque a pasta é partilhada com outros chats.
