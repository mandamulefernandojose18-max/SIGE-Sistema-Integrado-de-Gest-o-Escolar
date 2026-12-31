---
name: modelo-plano-aula
description: Usar SEMPRE que se criar, alterar, rever ou testar a geração dos planos de aula (apps/planos - ia.py, documentos.py, regras.py, figuras.py, docente.py, pedido à IA, Word ou PDF do plano). Obriga a seguir a estrutura dos dois planos-modelo fornecidos pelo professor, sem nenhuma equação em linha.
---

# Planos de aula pelos planos-modelo

Modelos oficiais do professor (consultar antes de mudar o formato; são só de leitura):

- `D:\Plano de aula Avancada\11_classe\Capacitores e Associacao de Resistores - 06-de-Outubro-de-2026.docx` (Física)
- `D:\Plano de aula Avancada\11_classe\Inequacoes fraccionarias (Resolucao analitica) - 08-de-Outubro-de-2026.docx` (Matemática)

Antes de criar ou alterar PDF, ler também `docs/REGRAS_EXCEL_E_PDF.md`.

## Ordem obrigatória do documento

1. Título «Plano de Aula» e o tema por subtítulo; papel Letter (21,6 × 27,9 cm).
2. Cabeçalho em duas colunas: Escola | Data; Disciplina / Classe | Lição n.º; Professor | Duração; Tema | Tipo de aula; Objectivo geral | Meios. Sem unidade temática nem lista de objectivos específicos no cabeçalho.
3. Pré-requisitos, num parágrafo.
4. Quadro: Tempo | Funções Didácticas | Objectivos específicos | Método | Actividades do professor | Actividades do aluno | Competências. Cinco momentos; em 90': 10, 20, 25, 25 e 10 minutos, com duas fases de Mediação e Assimilação.
5. Resumo Teórico e Dedução Científica: definição, subsecções numeradas com figura do tema ao lado, quadro comparativo.
6. Exemplos Resolvidos: quatro, do básico ao avançado, cada um em quadro «Dados | Fórmula e resolução», com verificação.
7. Quadros de sinais DENTRO da resolução, como tabela verdadeira, quando o tema os pede (∄ onde não existe).
8. Prática Autónoma (P1 a P4) e problema do quotidiano.
9. Desafio STEM contextualizado em Moçambique, valores declarados hipotéticos.
10. Bilhete de Saída (3 questões e «Critério de sucesso»).
11. TPC (T1 a T4).
12. Gabarito do Professor Completo: resolve tudo.
13. Nota Metodológica ao Docente; nas disciplinas experimentais, linha «Segurança: …».

## Regras inquebráveis

- **Nenhuma equação, fracção, potência, raiz ou unidade composta em linha**, em nenhum campo. LaTeX com `\frac`; no Word sai OMML e no PDF vertical. A verificação é `regras.matematica_linear`.
- Símbolos nunca saem como palavras nem negados ao contrário (`\nexists`, `\gtrless`, `\not\equiv`).
- **Máx. de páginas** é opcional, escolhido pelo professor (até 30), nas duas páginas (escola e docente).
- O professor só preenche: Classe, Turma(s), Disciplina, Tema, Duração, Tipo de aula, Lição n.º e Máx. de páginas. O resto é gerado.
- Ao serviço de IA não seguem nomes de pessoas nem da escola. Nada de dados fictícios apresentados como reais.
- **Figuras e gráficos só do próprio tema, desenhados com os valores e as equações deste plano**: o gráfico da função do exemplo resolvido, o seu quadro de sinais, a recta com a solução, o circuito com as grandezas do exercício, ou a figura que apoia a dedução. Reais e exactos (calculados pelo sistema, não inventados), nunca genéricos nem de enfeite. Sem figura verdadeira para o tema, não se põe nenhuma.

## Verificação antes de entregar

```powershell
cd D:\SIGE\backend; .\venv\Scripts\python.exe -m pytest -q tests -k "planos or latex or omml or matematica"
```

Ao mudar o formato, gerar um plano de ensaio e abrir o PDF para conferir, página a página, contra os modelos. O que não se conseguir igualar diz-se ao utilizador.

O tempo de geração tem regras próprias: skill `tempo-geracao-plano`.
