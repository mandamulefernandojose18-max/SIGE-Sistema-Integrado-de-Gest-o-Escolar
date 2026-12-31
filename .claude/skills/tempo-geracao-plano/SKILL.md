---
name: tempo-geracao-plano
description: Usar SEMPRE que se alterar a geração automática dos planos de aula (apps/planos/ia.py, o modelo de IA, o pedido, o número de chamadas, tentativas ou verificações). Obriga a que o plano saia em poucos segundos; um teste verifica o paralelismo e o prazo.
---

# Tempo de geração do plano de aula

**Regra: o plano sai em poucos segundos (objectivo até 20 s) e nunca passa de `ia.PRAZO_PLANO` (45 s).** Passado o prazo, o professor recebe uma mensagem para gerar de novo, em vez de ficar à espera.

## Como se cumpre (não desfazer)

1. O plano é pedido em partes paralelas (`ia.PARTES`); o gabarito vem depois, em dois pedidos pequenos (`ia.GRUPOS_GABARITO`), a resolver os exercícios já escritos.
2. Modelos rápidos (`ia.MODELOS_RAPIDOS`), mudáveis por `SIGE_IA_MODELO_PLANOS`. Uma parte que falhe (503, resposta má, equação em linha) salta para o modelo seguinte.
3. O que se corrige sem perguntar à IA corrige-se no código (`_verticalizar`, `_linhas`).
4. Segundo pedido para encurtar (máx. de páginas) só se o primeiro levou menos de metade do prazo.
5. Nunca voltar a pedir o plano inteiro num só pedido, nem usar o modelo grande gratuito (medido: 3 a 10 minutos).

## Antes de publicar

```powershell
cd D:\SIGE\backend; .\venv\Scripts\python.exe -m pytest -q tests/test_planos_docente.py -k "tempo or modelo or gabarito"
```

Depois de mudar modelos ou o pedido, medir com a IA real numa cópia isolada no servidor (sem gravar dados) e ler o documento gerado: **rapidez não dispensa rever as contas do gabarito**. Dizer ao utilizador o tempo medido e os erros encontrados.

Estrutura do documento: skill `modelo-plano-aula`.
