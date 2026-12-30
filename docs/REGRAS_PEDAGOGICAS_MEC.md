# 🇲🇿 Regras Pedagógicas e Curriculares Oficiais — MEC (Moçambique)

> **Norma Regulamentadora:** Ministério da Educação e Cultura da República de Moçambique (MEC)  
> **Sistema Educacional:** Sistema Nacional de Educação (SNE) — Ensino Secundário Geral (ESG)  
> **Módulos de Código:** `backend/common/utils/avaliacoes_mocambique.py`, `backend/apps/pautas/services.py` e `backend/apps/disciplinas/services.py`

---

## 1. Enquadramento e Base Geográfica Oficial

O SIGEIMA implementa integralmente o arcabouço normativo do Ministério da Educação e Cultura de Moçambique.

### 1.1. Divisão Político-Administrativa Oficial de Moçambique
O sistema integra no seu banco de dados a totalidade das **11 Províncias** e **161 Distritos** de Moçambique (`backend/apps/tenants/models.py` e `geografia_mocambique.py`), estruturando o código oficial de cada escola com base na sua localização:

```
[Código Província: 2 dig] [Código Distrito: 2 dig] S [Sequencial Escola: 4 dig]
Exemplo: 0808S0001 (Inhambane -> Massinga -> Escola 0001)
```

| Província | Código | Distritos Abrangidos |
| :--- | :---: | :--- |
| **Niassa** | `01` | Cuamba, Lago, Lichinga, Majune, Mandimba, Marrupa, Maua, Mecanhelas, Mecula, Metarica, Muembe, N'gauma, Sanga |
| **Cabo Delgado** | `02` | Ancuabe, Balama, Chiúre, Ibo, Macomia, Mecúfi, Meluco, Metuge, Mocímboa da Praia, Montepuez, Mueda, Muidumbe, Namuno, Palma, Quissanga |
| **Nampula** | `03` | Angoche, Eráti, Ilha de Moçambique, Lalaua, Larde, Malema, Meconta, Mecubúri, Memba, Mogincual, Mogovolas, Moma, Monapo, Mossuril, Muecate, Murrupula, Nacala-a-Velha, Nacala Porto, Nampula, Rapale, Ribáuè |
| **Zambézia** | `04` | Alto Molócue, Chinde, Derre, Gilé, Gurué, Ile, Inhassunge, Luabo, Lugela, Maganja da Costa, Milange, Mocuba, Mocubela, Molumbo, Mopeia, Morrumbala, Mulevala, Namacurra, Namarroi, Nicoadala, Pebane, Quelimane |
| **Tete** | `05` | Angónia, Cahora-Bassa, Changara, Chifunde, Chiuta, Dôa, Macanga, Magoé, Marara, Marávia, Moatize, Mutarara, Tete, Tsangano, Zumbo |
| **Manica** | `06` | Báruè, Chimoio, Gondola, Guro, Macate, Machaze, Macossa, Manica, Mossurize, Sussundenga, Tambara, Vanduzi |
| **Sofala** | `07` | Beira, Búzi, Caia, Chemba, Cheringoma, Chibabava, Dondo, Gorongosa, Machanga, Marínguè, Marromeu, Muanza, Nhamatanda |
| **Inhambane** | `08` | Funhalouro, Govuro, Homoíne, Inhambane, Inharrime, Inhassoro, Jangamo, Mabote, Massinga, Maxixe, Morrumbene, Panda, Vilankulo, Zavala |
| **Gaza** | `09` | Bilene, Chibuto, Chicualacuala, Chigubo, Chókwè, Chongoene, Guijá, Limpopo, Mabalane, Manjacaze, Mapai, Massangena, Massingir, Xai-Xai |
| **Maputo Província** | `10` | Boane, Magude, Manhiça, Marracuene, Matola, Matutuíne, Moamba, Namaacha |
| **Maputo Cidade** | `11` | KaMpfumo, Nlhamankulu, KaMaxakeni, KaMavota, KaMubukwana, KaTembe, KaNyaka |

---

## 2. Matriz Curricular Nacional (7ª à 12ª Classe)

O currículo escolar divide-se em dois ciclos de formação com disciplinas obrigatórias e cargas horárias semanais regulamentadas:

### 2.1. 1º Ciclo do Ensino Secundário Geral (7ª, 8ª e 9ª Classes)
Estruturado em **Tronco Comum** uniforme composto por **11 disciplinas**:

| # | Disciplina | Código Canónico | Carga Horária Semanal |
| :-: | :--- | :---: | :---: |
| 1 | Língua Portuguesa | `LP` | 5 horas |
| 2 | Matemática | `MAT` | 5 horas |
| 3 | Língua Inglesa | `ING` | 3 horas |
| 4 | Física | `FIS` | 3 horas |
| 5 | Química | `QUI` | 3 horas |
| 6 | Biologia | `BIO` | 3 horas |
| 7 | Geografia | `GEO` | 3 horas |
| 8 | História | `HIS` | 3 horas |
| 9 | Educação Visual | `EV` | 2 horas |
| 10 | Educação Física | `EF` | 2 horas |
| 11 | Agropecuária | `AGRO` | 2 horas |
| **Total** | **Tronco Comum 1º Ciclo** | | **34 horas / semana** |

### 2.2. 2º Ciclo — 10ª Classe (Tronco Comum Transversal)
A 10ª Classe opera como consolidação do ciclo geral com **12 disciplinas**:
- Língua Portuguesa (`5h`), Matemática (`5h`), Língua Inglesa (`3h`), Física (`3h`), Química (`3h`), Biologia (`3h`), Geografia (`3h`), História (`3h`), Introdução à Filosofia (`2h`), Educação Física (`2h`), Agropecuária (`2h`) e Tecnologias de Informação e Comunicação — TIC's (`2h`). **Total: 36 horas/semana**.

### 2.3. 2º Ciclo — 11ª e 12ª Classes (5 Secções / Áreas Curriculares Específicas)
A partir da 11ª Classe, os alunos ingressam obrigatoriamente numa das **5 Secções Pré-Universitárias Oficiais**:

```mermaid
flowchart TD
    Ciclo2["2º Ciclo do Ensino Secundário (11ª e 12ª Classes)"]
    
    subgraph Ciencias ["Área de Ciências"]
        CB["1. Ciências com Biologia (CB - 9 Disciplinas)"]
        CD["2. Ciências com Desenho (CD - 9 Disciplinas)"]
        CG["3. Ciências com Geografia (CG - 10 Disciplinas)"]
    end
    
    subgraph Letras ["Área de Letras"]
        LG["4. Letras com Geografia (LG - 9 Disciplinas)"]
        LH["5. Letras com História (LH - 9 Disciplinas)"]
    end

    Ciclo2 --> Ciencias
    Ciclo2 --> Letras
```

#### Composição Detalhada das 5 Secções:

1. **Ciências com Biologia (`CB` — 9 disciplinas):**
   Língua Portuguesa (`5h`), Língua Inglesa (`3h`), Introdução à Filosofia (`2h`), Educação Física (`2h`), Matemática (`5h`), Biologia (`4h`), Química (`4h`), Física (`4h`), TIC's (`2h`).
2. **Ciências com Desenho (`CD` — 9 disciplinas):**
   Língua Portuguesa (`5h`), Língua Inglesa (`3h`), Introdução à Filosofia (`2h`), Educação Física (`2h`), Matemática (`5h`), Física (`4h`), Desenho e Geometria Descritiva — DGD (`4h`), Química (`4h`), TIC's (`2h`).
3. **Ciências com Geografia (`CG` — 10 disciplinas):**
   Língua Portuguesa (`5h`), Língua Inglesa (`3h`), Introdução à Filosofia (`2h`), Educação Física (`2h`), Matemática (`5h`), Geografia (`4h`), Física (`4h`), Química (`3h`), Agropecuária (`2h`), TIC's (`2h`).
4. **Letras com Geografia (`LG` — 9 disciplinas):**
   Língua Portuguesa (`5h`), Língua Inglesa (`3h`), Língua Francesa (`3h`), Introdução à Filosofia (`3h`), História (`4h`), Geografia (`4h`), Matemática Aplicada (`3h`), Educação Física (`2h`), TIC's (`2h`).
5. **Letras com História (`LH` — 9 disciplinas):**
   Língua Portuguesa (`5h`), Língua Inglesa (`3h`), Língua Francesa (`3h`), Introdução à Filosofia (`3h`), História (`5h`), Geografia (`3h`), Introdução à Literatura (`3h`), Educação Física (`2h`), TIC's (`2h`).

> [!IMPORTANT] Princípio do Isolamento Estrito de Secção
> O motor curricular do SIGEIMA (`CURRICULO_REGRAS_AREAS`) impede que disciplinas exclusivas de Letras (ex: *Língua Francesa* ou *Introdução à Literatura*) constem em turmas de Ciências, ou que disciplinas como *Física*, *Química* e *Biologia* figurem em pautas de turmas de Letras.

---

## 3. Fórmulas Oficiais de Avaliação e Cálculo de Médias

Todas as notas de avaliação obedecem à escala numérica de **0 a 20 valores**.

### 3.1. Instrumentos Trimestrais de Avaliação
Em cada um dos 3 trimestres (`1_TRIMESTRE`, `2_TRIMESTRE`, `3_TRIMESTRE`), a avaliação é composta por:
- `teste1`: **1ª ACS** (1ª Avaliação Contínua e Sistemática — Obrigatória)
- `teste2`: **2ª ACS** (2ª Avaliação Contínua e Sistemática — Obrigatória)
- `teste3`: **3ª ACS** (3ª Avaliação Contínua — Opcional)
- `teste4`: **MAP** (Média de Avaliações Práticas / Laboratoriais — Opcional)
- `trabalho`: **MAS** (Média de Avaliações Sistemáticas / Trabalhos — Opcional)
- `avaliacao_trimestral`: **AT** (Avaliação Trimestral / ACP — Prova Global Obrigatória)

### 3.2. Condição de Fechamento da Média Trimestral (`MT`)
A nota da Média Trimestral (`MT`) só pode ser apurada se o aluno tiver:
- Pelo menos **duas avaliações contínuas válidas** (`1ª ACS` e `2ª ACS`);
- A prova **AT** realizada.
Se estes critérios não forem cumpridos, a situação da disciplina permanece **Pendente** (`MT = None`).

### 3.3. Fórmulas de Cálculo

1. **Média das Avaliações Contínuas (`MAC`):**
   Calcula a média aritmética simples de todas as avaliações contínuas efetivamente realizadas:
   $$\text{MAC} = \text{round}\left(\frac{\sum \text{Avaliações Contínuas Válidas}}{N}, 1\right)$$
   *(Nota de engenharia: zeros decorrentes de testes opcionais não realizados não devem rebaixar a média dos testes válidos já cumpridos).*

2. **Média Trimestral (`MT`):**
   Combina com peso 2 a média contínua (`MAC`) e com peso 1 a prova trimestral (`AT`), arredondando para o **inteiro mais próximo**:
   $$\text{MT} = \text{round}\left(\frac{2 \times \text{MAC} + \text{AT}}{3}\right)$$
   *Exemplos de arredondamento oficial:*
   - $9.50 \to 10$ (Positiva)
   - $9.49 \to 9$ (Negativa)
   - $13.50 \to 14$

3. **Média Final da Disciplina (`MFD` — Anual):**
   Média aritmética das 3 médias trimestrais arredondada para o inteiro mais próximo:
   $$\text{MFD} = \text{round}\left(\frac{\text{MT}_1 + \text{MT}_2 + \text{MT}_3}{3}\right)$$

---

## 4. Critérios Oficiais de Aprovação e Transição na Pauta Anual

A deliberação de fim de ano letivo segue regras estritamente diferenciadas por classe na função `avaliar_aprovacao_pauta()`:

```mermaid
flowchart TD
    Inicio["Avaliação da Situação Final do Aluno na Pauta"]
    QualClasse{"Qual é a Classe?"}
    
    subgraph RegraCiclo1e2 ["7ª, 8ª, 9ª, 10ª e 11ª Classes"]
        VerifGeral["Verifica: Média Geral >= 9.5"]
        VerifNegativas["Verifica: Quantidade de Negativas (MFD < 10)"]
        ZeroNeg{"Tem ZERO Negativas?"}
        AprovadoGeral["APROVADO (Transita de Classe)"]
        ReprovadoGeral["REPROVADO (Retido)"]
    end

    subgraph Regra12Classe ["12ª Classe (Conclusão do Ensino Secundário)"]
        Verif12_MG{"Média Geral >= 9.5?"}
        Verif12_MaxNeg{"Total de Negativas <= 2?"}
        Verif12_Piso{"Alguma Negativa é <= 7 valores?"}
        Aprovado12["APROVADO (Conclui o Ensino Secundário)"]
        Reprovado12["REPROVADO"]
    end

    Inicio --> QualClasse
    QualClasse -- "7ª, 8ª, 9ª, 10ª ou 11ª" --> VerifGeral --> VerifNegativas --> ZeroNeg
    ZeroNeg -- Sim --> AprovadoGeral
    ZeroNeg -- Não (1 ou mais) --> ReprovadoGeral

    QualClasse -- "12ª Classe" --> Verif12_MG
    Verif12_MG -- Não --> Reprovado12
    Verif12_MG -- Sim --> Verif12_MaxNeg
    Verif12_MaxNeg -- Não (> 2) --> Reprovado12
    Verif12_MaxNeg -- Sim --> Verif12_Piso
    Verif12_Piso -- Sim (Nota 7, 6, 5...) --> Reprovado12
    Verif12_Piso -- Não (Negativas >= 8) --> Aprovado12
```

### 4.1. Regra Geral da 7ª à 11ª Classe: Princípio dos 100% de Positivas
- O estudante **SÓ APROVA** se obtiver $\text{MFD} \ge 10$ valores em **TODAS as disciplinas** da sua grelha curricular (**exatamente zero negativas**).
- Uma única nota negativa ($\le 9$ valores) em qualquer disciplina determina a **Reprovação / Retenção** imediata do aluno.

### 4.2. Regra Especial da 12ª Classe (Regime de Tolerância Pré-Universitário)
Na 12ª Classe, o aluno é considerado **Aprovado** se satisfizer simultaneamente três condições:
1. **Média Geral Anual $\ge 9.5$ valores** ($\ge 10$ arredondado);
2. **No máximo 2 disciplinas com nota negativa** ($\le 9$ valores);
3. **Piso Mínimo de 8 valores:** Nenhuma nota negativa pode ser inferior a 8 valores.
> **Alerta Normativo:** Se um aluno da 12ª classe tiver uma nota negativa de 7, 6 ou 5 valores, ele está **automaticamente reprovado**, mesmo que sua média geral seja superior a 14 valores.

---

## 5. Escala Qualitativa de Avaliação e Anotações Oficiais

### 5.1. Tabela Qualitativa Oficial de Comportamento / Aproveitamento

| Intervalo de Notas | Sigla Oficial | Classificação Qualitativa | Destaque Visual |
| :---: | :---: | :--- | :---: |
| **18.5 a 20.0** | **E** | Excelente | Azul / Preto |
| **16.5 a 18.4** | **MB** | Muito Bom | Azul / Preto |
| **13.5 a 16.4** | **B** | Bom | Preto |
| **9.5 a 13.4** | **S** | Suficiente (Positiva) | Preto |
| **0.0 a 9.4** | **NS** | Não Suficiente (Negativa) | **Vermelho** |

### 5.2. Siglas Oficiais de Anotação Regulamentar (`anotacao`)
No livro de ponto, caderneta eletrónica e pautas de turma:
- **`D` — Dispensado:** Aluno com desempenho superior dispensado por regulamento.
- **`T` — Transferido:** Aluno transferido para outro estabelecimento durante o período.
- **`VT` — Veio Transferido:** Aluno admitido por transferência de outra escola.
- **`F` — Faleceu:** Falecimento comunicado e comprovado.
- **`AM` — Anulou a Matrícula:** Cancelamento formal de matrícula a pedido ou médico.
- **`PPF` — Perdeu por Faltas:** Ultrapassou o limite legal de faltas não justificadas.
- **`PDF` — Perdeu por Disciplina:** Excluído por processo disciplinar homologado.

---

## 6. Regime de Exames Nacionais e Parametrização de Classes com Exame

### 6.1. Padrão Oficial do Sistema Nacional de Educação (SNE)
No Ensino Secundário Geral de Moçambique, as classes dividem-se formalmente entre **Classes de Exame Nacional** e **Classes de Avaliação Contínua e Prova Trimestral**:

| Classe | Ciclo Curricular | Regime de Exame Oficial MEC | Campo: `A Classe tem Exame: Sim ou Não` |
| :---: | :---: | :---: | :---: |
| **7ª Classe** | 1º Ciclo (ESG) | Sem Exame Nacional | **Não (Sem Exame)** |
| **8ª Classe** | 1º Ciclo (ESG) | Sem Exame Nacional | **Não (Sem Exame)** |
| **9ª Classe** | 1º Ciclo (ESG) | Sem Exame Nacional | **Não (Sem Exame)** |
| **10ª Classe** | Conclusão do 1º Ciclo (ESG) | **Com Exame Nacional de Conclusão** | **Sim (Com Exame)** |
| **11ª Classe** | 2º Ciclo Pré-Universitário | Sem Exame Nacional | **Não (Sem Exame)** |
| **12ª Classe** | Conclusão do ESG / Pré-Universitário | **Com Exame Nacional de Admissão/Conclusão** | **Sim (Com Exame)** |

### 6.2. Parametrização Flexível por Escola (`config_classes_exames`)
Para além do Ensino Secundário Geral, o SIGEIMA atende escolas técnicas, institutos médios, centros vocacionais e ensino primário/básico. Por este motivo, cada escola tem total autonomia pedagógica para:
1. Definir explicitamente para qualquer classe ou nível curricular a resposta à pergunta: **"A Classe tem Exame: Sim ou Não"**;
2. Alternar o status com um único clique na tabela de classes (`/api/v1/escola-admin/classes-exames/`);
3. Restaurar a qualquer instante os padrões oficiais do MEC através do botão institucional *"Restaurar Padrão MEC (10ª e 12ª com Exame)"*.
4. Exibir badges informativos automáticos nas pautas, criação de turmas e matrizes curriculares: `Sim (Com Exame)` ou `Não (Sem Exame)`.

### 6.3. Distinção Obrigatória de Modelo: Regime por Classes (1ª à 12ª) vs Regime por Níveis Técnicos
A escolha do modelo estrutural é de responsabilidade da instituição e define as regras em todo o ecossistema escolar:
- **Se a Instituição escolher Regime por Classes:**
  O sistema restringe e permite cadastrar **exclusivamente da 1ª à 12ª Classe** (`1ª Classe`, `2ª Classe` ... `12ª Classe`), impedindo a criação de nomenclaturas divergentes. O critério oficial é: **"A Classe tem Exame: Sim ou Não"**.
- **Se a Instituição escolher Regime por Níveis:**
  O sistema restringe e permite cadastrar **exclusivamente Níveis numéricos** (`Nível 1`, `Nível 2`, `Nível 3`, `Nível 4`, `Nível 5`...), atendendo a institutos médios técnicos, politécnicos e vocacionais. O critério oficial é: **"O Nível tem Exame: Sim ou Não"**.

### 6.4. Pauta Oficial de Exames Nacionais e de Nível

A Pauta de Exames no SIGEIMA materializa fielmente o modelo do MEC para publicação de resultados finais:

1. **Dados Reais e Integridade Absoluta:**
   - As disciplinas da turma e as **Médias de Frequência da Disciplina (MFD)** têm origem estritamente nas avaliações dos 3 trimestres lançadas nas cadernetas e pautas de frequência. É proibido qualquer dado ou média fictícia.
   - A visualização é exclusiva para classes ou níveis parametrizados como **"Com Exame"** (padrão MEC: 10ª e 12ª Classes).

2. **Estrutura de Colunas e Fórmula Ponderada:**
   - **Disciplinas com Exame:** `M. Freq` | `1ª Época` | `2ª Época` | `NF` (Nota Final).
     Fórmula da Nota Final com percentagens configuráveis:
     $$\text{NF} = \text{round}\left(\frac{\text{MFreq} \times \text{Peso}_{\text{Freq}} + \text{NE} \times \text{Peso}_{\text{Exame}}}{100}\right)$$
     *(Onde $\text{NE}$ é a nota de exame considerada, e $\text{Peso}_{\text{Freq}} + \text{Peso}_{\text{Exame}} = 100\%$, padrão: 50% Frequência e 50% Exame).*
   - **Disciplinas sem Exame (na mesma turma):** Exibe a coluna única `M. Freq` e a Nota Final é a própria média de frequência (100%).

3. **Regra de Aprovação na 1ª Época e Direito à 2ª Época:**
   - **Nota Mínima do Exame (Parametrizável de 0 a 20 valores, padrão: 10.0):**
     - **Se a nota da 1ª Época $\ge \text{Nota Mínima}$:** O aluno é **Aprovado no Exame** na 1ª época. A nota de exame considerada é a da 1ª época ($\text{NE} = \text{Nota}_{\text{1ª}}$) e o aluno não necessita realizar a 2ª época.
     - **Se a nota da 1ª Época $< \text{Nota Mínima}$:** O aluno não aprovou na 1ª época e **tem direito a realizar a 2ª Época**.
       - Enquanto não realizar a 2ª época, a sua situação fica classificada como **`2ª Época`**.
       - Ao realizar a 2ª época, a nota considerada para o cálculo da Média Final passa a ser a da 2ª época ($\text{NE} = \text{Nota}_{\text{2ª}}$). Se $\ge \text{Nota Mínima}$, o aluno é aprovado no exame; caso contrário, é reprovado.

4. **Deliberação Final e Estatística:**
   - **Resultado Final do Aluno:** `Aprovado`, `2ª Época` (caso tenha disciplina aguardando a 2ª época) ou `Reprovado`.
   - **Média Final Global:** Média aritmética de todas as Notas Finais das disciplinas da matriz.
   - **Disciplinas em Atraso:** Relação nominal das matérias em que o aluno obteve nota final negativa.
   - **Quadro Estatístico Oficial:** Contabilização de Inscritos, Não Avaliados, Avaliados, Aprovados, 2ª Época e Reprovados, discriminados por Homens (HM) e Mulheres (M) com taxas percentuais de aproveitamento.

5. **Alimentação Direta de Documentos Oficiais:**
   - A pauta de exame homologada é a fonte exclusiva de notas para o **Certificado de Habilitações Literárias** e para a **Declaração Escolar com Notas** dos alunos concluintes de classes com exame.




6. **Limiares configuráveis por escola (Definições > Regras Pedagógicas):**
   - A nota mínima de aprovação (ou de transição), e o máximo de disciplinas negativas, definidos pela Direcção Pedagógica para cada classe e ano lectivo, são lidos num único ponto (`apps/pedagogico/parametros.py`, função `limiares_aprovacao`).
   - Nota positiva = nota que, arredondada, atinge a nota mínima (nota mínima 10: 9,5 é positiva, 9,4 é negativa). Aplica-se à pauta de exames, ao resultado final do aluno, às cores vermelhas das negativas e ao Aprovado/Reprovado e Transita/Não Transita de boletins, declarações, certificados e pautas em PDF, Word e Excel (`limite_positiva()` em `documentos/services/regras_medias.py`).
   - Enquanto a regra da classe não estiver definida, vale o padrão MEC: nota mínima 10 e nenhuma disciplina negativa.
   - Anos e trimestres deixaram de estar fixos: o ano de ingresso por omissão é o ano lectivo activo da escola (ou o ano corrente) e o dashboard Master não mostra ano, trimestre ou dias de assinatura inventados.

7. **Parâmetros gerais por escola (Definições da escola > Parâmetros gerais):**
   - Prazo de alerta de transferências pendentes (por omissão 7 dias), tamanho máximo de cada anexo (5 MB) e máximo de anexos por processo (5). Ficam em `Escola.parametros_gerais` (JSON), com catálogo, intervalos e padrões em `apps/tenants/parametros_gerais.py`; endpoint `GET/PUT /api/v1/escola-admin/parametros-gerais` (Direcção). Campo vazio = padrão.
   - Faixa de idades das estatísticas de início do ano (padrão 11 a 25): `estatistica_idade_min` e `estatistica_idade_max` (a mínima tem de ser menor que a máxima); idades fora da faixa agrupam-se em «≤ mín» e «≥ máx» nos mapas da turma, classe e escola.