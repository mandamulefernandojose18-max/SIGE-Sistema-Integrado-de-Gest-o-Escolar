"""
Guias "como se faz" por módulo do SIGEIMA. Texto fiel a docs/MANUAL_DE_MODULOS_E_OPERACAO.md e
docs/DOCUMENTACAO_COMPLETA_DO_SISTEMA.md. Quando a documentação mudar, actualizar também aqui.

Cada guia: id, chaves (palavras-chave já normalizadas, com espaço à volta), texto, destino (id do ecrã do menu) e rótulo do atalho.
"""

GUIAS = [
    {'id': 'planos_limites', 'destino': 'gestor-planos', 'rotulo': 'Abrir Gestor de planos',
     'chaves': [' limite do plano', ' limites do plano', ' novo limite', ' limites por item', ' editar plano', ' novo plano', ' criar plano', ' plano de pagamento', ' planos de pagamento'],
     'texto': 'No Gestor de planos o Super Admin edita cada plano (nome, preço em MZN, descontos, máximo de alunos e de professores, permissões) e cria planos novos em Novo plano; é o único sítio onde se gerem os pacotes e os seus preços (a página Gestão de Escolas já não repete essa tabela). '
              'Em Novo plano indica o nome, o código, o tipo de instituição (por aluno ou por formando), pelo menos um escalão, o desconto de cada período e, se quiseres, os limites (vazio = sem limite); o preço mensal de referência é o mínimo do primeiro escalão. '
              'Cada plano tem escalões de volume: em Editar plano, Novo escalão define de quantos a quantos alunos (ou formandos) vale, o preço por aluno e o mínimo mensal; o último escalão vai «até ∞» (infinito). A mensalidade é o maior valor entre a tarifa do escalão vezes os alunos activos e o mínimo mensal. Os alunos activos são lidos sozinhos do sistema; só se indica o número à mão quando a escola ainda não tem alunos activos. Cada entrada, saída ou transferência de aluno actualiza logo o preço: a Gestão de Escolas mostra os activos e o valor por mês, o Super Admin e a Direcção são notificados. Nos planos por escalões a escola é sempre facturada pelos alunos activos; as faturas já emitidas ficam como estão. '
              'No cartão do plano, os botões Mensal, Trimestral, Semestral e Anual mostram os preços de cada período, e Calcular para a escola abre o simulador: escolhe a escola, o número de alunos vem preenchido e vê a mensalidade prevista e o valor para 1, 3, 6 ou 12 meses. '
              'Em Limites adicionais por item, Novo limite acrescenta um limite de Turmas ou de Disciplinas; a escola deixa de poder criar mais quando o atinge. '
              'Os botões Mensal, Trimestral, Semestral e Anual mudam o preço mostrado nos cartões. O botão do caixote do lixo elimina um plano que nenhuma escola use; se houver escolas nele, mude-as para outro plano ou desactive-o.'},
    {'id': 'menu_expansivo', 'destino': None,
     'chaves': [' menu lateral', ' menu retraido', ' menu expansivo', ' menu pequeno', ' so icones', ' expandir menu', ' menu some',
                ' icones do menu', ' cores do menu', ' cor do menu', ' ponto vermelho'],
     'texto': 'No computador o menu lateral fica retraído, só com ícones. Aproxime o cursor do menu para o expandir e mostrar os nomes; ao afastar o cursor, volta a retrair. No telemóvel abre e fecha pelo botão do menu. A cor de cada ícone indica a família: azul para gestão, violeta para organização pedagógica, verde para notas e resultados, laranja para exames e provas, turquesa para alunos e secretaria, amarelo para finanças e rosa para comunicação. No menu retraído, um ponto vermelho num ícone indica pendentes (homologação ou alertas).'},
    {'id': 'sistema_manutencao', 'destino': None,
     'chaves': [' em manutencao', ' manutencao', ' 404', ' not found', ' pagina nao encontrada', ' sistema indisponivel', ' nao abre o sistema', ' site em baixo'],
     'texto': 'Se aparecer a mensagem «O sistema está temporariamente em manutenção para melhorias e atualizações», o SIGEIMA está a ser actualizado. '
              'Os seus dados estão seguros. Aguarde alguns minutos e carregue em Tentar novamente (ou actualize a página). Se passar muito tempo, contacte o suporte.'},
    {'id': 'lixeira', 'destino': None,
     'chaves': [' lixeira', ' recuperar', ' restaurar', ' apaguei', ' apagado sem querer', ' eliminei sem querer', ' desfazer eliminacao'],
     'texto': 'O que se apaga no sistema (alunos, turmas, professores, disciplinas, provas, pagamentos, etc.) vai para a Lixeira durante 30 dias. '
              'A Direcção (Administrador e Director) abre-a no menu lateral, em Lixeira: filtre por módulo, pesquise pelo nome e carregue em Restaurar para devolver o item com os registos que dependiam dele, ou em Eliminar de vez. '
              'Passados 30 dias os itens são eliminados definitivamente.'},
    {'id': 'ano_lectivo', 'destino': None,
     'chaves': [' pagina vazia', ' em branco', ' nao aparece', ' nao carrega', ' buscar ', ' escolher o ano', ' escolha o ano'],
     'texto': 'Na maioria dos módulos a página só mostra dados depois de escolher o Ano Lectivo e carregar em "Buscar". '
              'Se a página está vazia, escolha o Ano Lectivo no topo da página e clique em Buscar.'},
    {'id': 'campos_dependentes', 'destino': None,
     'chaves': [' seleccione primeiro', ' selecione primeiro', ' escolha primeiro', ' preencha primeiro', ' aguarde o cadastro', ' aguarde a atribuicao',
                ' campo bloqueado', ' campo esbatido', ' nao consigo escolher a turma', ' nao consigo escolher a classe', ' nao consigo escolher a disciplina',
                ' nao deixa escolher', ' ainda nao ha turmas', ' ainda nao ha classes', ' campos em cascata', ' campo cinzento'],
     'texto': 'Um campo que depende de outro (por exemplo Turma depende de Classe, Disciplina depende de Turma, Distrito depende de Província) fica esbatido e não aceita cliques nem teclas enquanto o campo anterior estiver vazio. '
              'Ao tentar usá-lo aparece um aviso junto dele («Seleccione primeiro a Classe.») e o campo em falta fica em destaque e com o cursor, pronto a preencher. '
              'Se a lista está vazia porque ainda não foi cadastrada, o aviso diz o que falta: quem pode cadastrar vê «Cadastre primeiro as Turmas» com um botão que abre a página certa; '
              'quem depende de outro portal vê «Aguarde o cadastro das Turmas pelo Sector Pedagógico» (o professor vê «Aguarde a atribuição das Turmas e Disciplinas pelo Sector Pedagógico»). '
              'Quem cadastra: Classes e Disciplinas, o Plano Curricular (Direcção e Sector Pedagógico); Turmas, o Sector Pedagógico ou a Direcção; Alunos, a Secretaria; Professores, a Secretaria. '
              'O mesmo vale para o cargo pedagógico (Cargo → Classe → Turma ou Disciplina), os exames (Classe → Turma), a naturalidade (Província → Distrito), a matrícula feita pelo Super Admin (Escola → Classe → Turma) e o Nome do Encarregado (preencha primeiro o nome do pai, da mãe ou do aluno). '
              'Os filtros que têm a opção «Todas» (Alunos, Turmas, Transferências, Pautas) nunca ficam bloqueados. '
              'Assim que o campo anterior é escolhido, o campo seguinte abre sozinho.'},
    {'id': 'matricula', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' matricula', ' matricular', ' inscrever', ' inscricao', ' cadastrar aluno', ' ficha do aluno', ' registar aluno'],
     'texto': 'Em Alunos & Matrículas faz-se o registo biográfico completo (filiação, NUIT, identificação, província, distrito e local de residência (bairro/povoado), contactos e turma). '
              'O seletor de classe só mostra as classes do Plano Curricular; ao escolher turma, o aluno herda a classe e a área dessa turma. '
              'Usam este módulo a Chefe de Secretaria, o Administrador e o DAP. '
              'No campo "Repetente?", com "Não" o aluno frequenta todas as disciplinas da Classe e da Secção / Área; com "Sim", o sistema marca as disciplinas reprovadas no ano anterior (ou escolhe-se à mão). '
              'São opcionais os documentos de identificação (PDF, JPG ou PNG) e a fotografia meio corpo (corpo inteiro ou sem rosto visível é recusada). '
              'A idade aparece sozinha ao escolher a data de nascimento e sai no Boletim de Matrícula.'},
    {'id': 'inscricoes_online', 'destino': 'inscricoes-online', 'rotulo': 'Abrir Inscrições Online',
     'chaves': [' inscricao online', ' inscricoes online', ' auto inscricao', ' autoinscricao', ' periodo de inscricoes', ' periodo de inscricao',
                ' prazo de inscricao', ' prazo de inscricoes', ' taxa de inscricao', ' multa', ' pedidos de inscricao', ' aprovar inscricao'],
     'texto': 'O candidato ou o encarregado pede a inscrição na página de entrada, em «Fazer Auto-Inscrição Online», sem conta: escolhe Província, Distrito, Escola e Classe, '
              'preenche os dados e escolhe pagar online (M-Pesa, e-Mola ou transferência, para as contas da escola) ou presencialmente. Recebe uma referência e consulta o pedido com ela e a data de nascimento. Depois de enviar, ou ao consultar, pode descarregar o Boletim de Inscrição em PDF, com a nota do estado do pagamento (por efectuar, comunicado por confirmar ou confirmado). '
              'Na página Inscrições Online a Direcção define o ano lectivo a que as inscrições se destinam (o activo ou o seguinte), o início, o fim, a taxa, as multas por atraso no pagamento (percentagem a partir de uma data) e abre ou fecha as inscrições; '
              'depois do fim o portal mostra «O período de inscrições expirou». As Finanças ou a Direcção confirmam o pagamento; a multa é calculada sozinha pela data em que se pagou. '
              'Só com o pagamento confirmado a Secretaria ou a Direcção aprovam: o sistema cria o aluno, a matrícula, o código de acesso e o recibo, e coloca-o na turma escolhida. '
              'O candidato levanta o código de acesso na Secretaria. Para abrir é preciso ter classes, taxa maior que zero e as Contas de Pagamento configuradas.'},
    {'id': 'turmas', 'destino': 'turmas', 'rotulo': 'Abrir Turmas',
     'chaves': [' criar turma', ' criar uma turma', ' crio turma', ' crio uma turma', ' formacao automatica', ' lotacao', ' renumerar', ' capacidade da turma',
                ' proteger notas', ' proteger as notas', ' desproteger notas', ' eliminar turma'],
     'texto': 'Em Turmas & Capacidade o DAP, o Director e o Administrador criam turmas (uma a uma ou em lote, capacidade padrão 50). '
              'A classe e a secção/área vêm do Plano Curricular. A barra de ocupação fica verde abaixo de 80%, amarela a partir de 80% e vermelha quando a turma está lotada. '
              'O ano lectivo das turmas é sempre o ano activo da escola, atribuído automaticamente. Uma turma cheia não recebe mais alunos na matrícula nem na transferência, e a transferência é só entre turmas da mesma classe (para mudar de classe use o Percurso). A Formação Automática distribui os alunos sem turma por ordem alfabética ou equilibrando o género. Os alunos de anos anteriores só entram com matrícula definitiva no ano activo: lance o resultado ou renove a matrícula em Percurso & Matrícula por Ano. Na 10.ª, 11.ª e 12.ª classes as turmas seguem a ordem das Secções / Áreas (primeiro as do grupo A, depois B, depois C); em cada área só se abre a turma seguinte quando a anterior está completa, e o aluno fica sempre na área em que se matriculou. Alunos sem Secção / Área não são enturmados. Em cada área, também na criação manual e em lote, só se cria a turma seguinte depois de a anterior atingir o número máximo. O botão de renumerar turmas repõe a numeração por essa ordem. '
              'Proteger as notas (ligado de origem): enquanto estiver ligado, uma turma com notas não pode ser eliminada. Só a Direcção usa os botões «Desproteger notas» e «Proteger notas»; '
              'uma turma eliminada fica na Lixeira 30 dias, com as notas; ao restaurá-la, os alunos que continuam sem turma, na mesma classe, voltam a ser colocados nela.'},
    {'id': 'plano_curricular', 'destino': 'plano-curricular', 'rotulo': 'Abrir Plano Curricular',
     'chaves': [' plano curricular', ' cadastrar disciplina', ' adicionar disciplina', ' classe tem exame', ' areas e seccoes', ' categoria a1', ' seccao a ', ' letras com biologia', ' disciplinas da categoria'],
     'texto': 'O Plano Curricular (Área Pedagógica) é uma só página com 4 passos: 1) Classe/Nível e se tem exame; 2) Disciplinas da classe, escolhidas do catálogo "Todas Disciplinas de Ensino"; '
              '3) Áreas/Secções; 4) Disciplinas por área (com "Tem exame?" quando a classe tem exame). Edita a Direcção, o DAP e a Chefe de Secretaria; os restantes só consultam. '
              'Este plano condiciona turmas, matrículas, pautas e exames. '
              'Na 10ª, 11ª e 12ª classes, no passo 3 escolhe-se a Secção (A, B ou C), a Área preenche-se sozinha e escolhe-se a Categoria (A1, A2, B1 a B4, C1 ou C2); '
              'o nome fica, por exemplo, "Área de Comunicação e Ciências Sociais - A1". As disciplinas (tronco comum e da categoria) marcam-se nos botões e grava-se em "Guardar Área / Secção"; '
              'as que faltarem na classe são criadas. Cada disciplina tem a sua própria carga horária semanal (h/sem), escrita ao lado do botão; o ecrã soma o total por grupo e da categoria, e «Preencher as vazias com» aplica um valor às que ainda não têm. A carga é da disciplina na classe, por isso vale para todas as categorias que a leccionam. "Outra área (nome livre)" continua disponível. '
              'Na matrícula, ao escolher essa Secção / Área, as disciplinas aparecem em botões: todas marcadas para o aluno não repetente; o repetente escolhe as que vai frequentar.'},
    {'id': 'alocacao_docente', 'destino': 'professores', 'rotulo': 'Abrir Atribuição & Docentes',
     'chaves': [' alocacao', ' alocar professor', ' atribuir disciplina', ' carga horaria do professor', ' horas extras', ' carreira'],
     'texto': 'Em Atribuição & Docentes (DAP e Administrador) associa-se Professor + Turma + Disciplina; isso cria automaticamente as grelhas dos 3 trimestres da caderneta. '
              'O sistema controla a carga horária semanal e separa horas normais de horas extras.'},
    {'id': 'lancar_notas', 'destino': 'caderneta', 'rotulo': 'Abrir a Caderneta',
     'chaves': [' lancar nota', ' lancar as notas', ' lancamento de nota', ' caderneta', ' como lanco', ' registar nota'],
     'texto': 'As notas são lançadas na Caderneta pelo professor da disciplina: no ano lectivo certo aparecem as suas turmas e o botão "Lançar as notas". '
              'Só o professor lança notas e só nas suas turmas (os outros perfis consultam e exportam). A MT só é apurada com a 1.ª e 2.ª ACS e a AT. '
              'Fora do prazo, ou com a pauta fechada, a Direcção/DAP pode conceder um desbloqueio temporário. '
              'No ecrã, a Caderneta e a Pauta mostram os cabeçalhos dos três trimestres sempre legíveis e não têm moldura exterior, só as linhas interiores.'},
    {'id': 'desbloqueio', 'destino': 'desbloqueio', 'rotulo': 'Abrir Desbloqueio de Trimestre',
     'chaves': [' desbloque', ' prazo de notas', ' prazos de lancamento', ' reabrir trimestre', ' fora do prazo'],
     'texto': 'Em Desbloqueio de Trimestre (DAP e Director) definem-se as datas de abertura e encerramento do lançamento de notas dos 3 trimestres, '
              'e pode dar-se a um professor uma autorização temporária e justificada para lançar ou corrigir notas fora do prazo ou com a pauta fechada.'},
    {'id': 'pautas', 'destino': 'pautas', 'rotulo': 'Abrir Pautas & Actas',
     'chaves': [' emitir pauta', ' pauta geral', ' acta', ' actas', ' conselho de avaliacao', ' conselho de notas', ' fechar pauta'],
     'texto': 'Em Pautas & Actas (Director de Turma, DAP e Director) há duas abas: a Pauta Geral da Turma (disciplinas com 1.º, 2.º, 3.º trimestre e MFD, negativas, média geral e resultado) '
              'e a Acta do Conselho de Avaliação (valores por extenso). Exporta-se em Excel e PDF (A4 paisagem). O Director de Turma define data, hora e presidente da sessão do conselho.'},
    {'id': 'exames', 'destino': 'exames', 'rotulo': 'Abrir Exames',
     'chaves': [' pauta de exame', ' lancar nota de exame', ' nota de exame', ' notas de exame', ' parametros do exame', ' nota final do exame',
                ' termo de exame', ' termos de exame', ' termos dos exames'],
     'texto': 'Em Exames só aparecem as turmas de classes "Com Exame" (padrão MEC: 10.ª e 12.ª). A frequência vem das cadernetas dos 3 trimestres; em "Parâmetros do Exame" definem-se os pesos (a soma tem de ser 100%) e a nota mínima. '
              'Lançam-se as notas da 1.ª e 2.ª época e guarda-se; exporta-se em Excel ou PDF. As classificações alimentam o Certificado e a Declaração com Notas. '
              'O botão «Termos de Exame» (Direcção e Director Pedagógico) emite em PDF o Termo de Exame de um candidato ou de toda a turma, um por folha, com o número no Livro de Termos, que se mantém nas reemissões.'},
    {'id': 'termos_exame_guia', 'destino': 'termos-exame', 'rotulo': 'Abrir Termos de Exame',
     'chaves': [' termo de exame', ' termos de exame', ' termos dos exames', ' livro de termos', ' emitir termo'],
     'texto': 'Em Termos de Exame (portal da Secretaria) escolha o ano lectivo e Buscar, depois a Classe, a Turma de Exame e o Candidato (ou todos) e clique em Emitir PDF; ao exportar escolhe-se se sai com o carimbo da escola. '
              'Sai um termo por folha, com identificação e filiação do candidato, frequência, 1.ª e 2.ª época, média final por extenso, resultado e as assinaturas do Presidente do Júri, do Chefe da Secretaria e do Director. '
              'O número do termo é atribuído na primeira emissão e não muda. Só têm termo os candidatos admitidos a exame; enquanto faltar uma nota de exame, a média e o resultado ficam em branco. '
              'A Direcção e o Director Pedagógico emitem os mesmos termos na página Exames.'},
    {'id': 'juris', 'destino': 'calendario-exames', 'rotulo': 'Abrir Calendário e Júris dos Exames',
     'chaves': [' juri', ' juris', ' excluidos do exame', ' alunos excluidos'],
     'texto': 'Em Área Pedagógica → Calendário e Júris dos Exames consulta-se o calendário das provas, os júris e os alunos excluídos dos exames.'},
    {'id': 'estatistica', 'destino': 'estatisticas-aproveitamento', 'rotulo': 'Abrir Estatística de Aproveitamento',
     'chaves': [' estatistica', ' taxa de aprovacao', ' ranking de reprovacao', ' aproveitamento'],
     'texto': 'A Estatística de Aproveitamento (DAP, Director e Administrador) tem 4 níveis: resumo da escola, por classe, por turma (com o Director de Turma) e por disciplina e docente. Exporta-se em PDF e Excel.'},
    {'id': 'certificados', 'destino': 'certificados', 'rotulo': 'Abrir Certificados & Declarações',
     'chaves': [' certificado', ' declaracao', ' comprovativo de matricula', ' habilitacoes'],
     'texto': 'Em Certificados & Declarações (Chefe de Secretaria e Director) emitem-se Conclusão de Classe/Ciclo, Guia de Transferência, Declaração com Notas e Comprovativo de Matrícula, '
              'cada um com código único e QR Code de verificação. Também pode imprimir-se pela Central de Impressão (PDF, Word ou Excel). '
              'O Certificado de Habilitações só existe para classes com exame, ou marcadas «Fecha o ciclo» em Percurso & Matrícula por Ano → Ciclos e certificado, '
              'e só para quem tem «Aprovado» em TODAS as disciplinas exigidas pelo ciclo, quer todas no mesmo ano, quer em anos diferentes. O ano de conclusão é o da última aprovação. '
              'Se faltar uma disciplina o certificado fica Bloqueado e o sistema mostra quais faltam (a emissão individual, em lote e o registo são recusados). '
              'Só a Secretaria e a Direcção emitem a primeira via; fica gravada uma cópia das notas, e a 2.ª via sai igual. A anulação exige motivo. '
              'O número do livro de Termo de Exames impresso na declaração e no certificado é o do Termo de Exame do aluno nesse ano lectivo (o da folha é o mesmo): '
              'emita primeiro o Termo; enquanto não for emitido, o documento sai com o espaço em branco para preencher à mão. Para emitir um documento de um ano anterior, escolha o ano lectivo na Central de Impressão e clique em Buscar: aparecem as turmas e os alunos desse ano, e boletim, declaração, ficha, boletim de matrícula, recibos e pautas saem com os dados desse ano. O Certificado é da classe concluída e mostra sempre o ano de conclusão: pode ser emitido mesmo depois de o aluno passar de ano (escolha o ano e a turma da conclusão), individualmente ou em lote. No portal, o aluno escolhe o ano lectivo e clica em Buscar para ver e descarregar as notas desse ano. Mudar o ano activo da escola não altera os documentos de anos findos. '
              'Os nomes e as categorias de quem assina vêm das contas do Director e do Chefe da Secretaria (Definições, Direcção da Escola); sem registo ficam em branco, tal como o número da pauta. '
              'A naturalidade no certificado é a da ficha do aluno (Província e Distrito); se não estiver registada, fica em branco: preencha-a na ficha antes de emitir.'},
    {'id': 'pagar_propina', 'destino': 'aluno-pagamentos', 'rotulo': 'Abrir As Minhas Propinas',
     'chaves': [' como pago', ' pagar propina', ' pagar a propina', ' pagamento por', ' m pesa', ' mpesa', ' e mola', ' emola', ' recibo'],
     'texto': 'Pode pagar a propina por carteira móvel (M-Pesa ou e-Mola), POS, transferência bancária ou numerário. No Espaço do Aluno → As Minhas Propinas vê as faturas pendentes e pagas e, depois de transferir, comunica a referência para a escola confirmar; '
              'o recibo oficial (REC-...) só mostra "PAGO" depois de o pagamento ser confirmado, e até lá mostra "NÃO PAGO". Na secretaria pode liquidar-se mediante comprovativo (talão, mensagem M-Pesa/e-Mola ou dinheiro).'},
    {'id': 'cobrar_propina', 'destino': 'pagamentos', 'rotulo': 'Abrir Propinas & Mensalidades',
     'chaves': [' gerar propina', ' gerar cobranca', ' cobranca', ' cobrancas', ' faturacao em lote', ' plano de pagamento', ' tabela de propinas', ' liquidar', ' recibo em duplicado', ' recibo duplicado', ' duas vias', ' segunda via do recibo'],
     'texto': 'Em Propinas & Mensalidades (Financeiro, Chefe de Secretaria, Director e Administrador) há duas abas: Cobranças (geração individual ou em lote por turma e mês, e liquidação multicanal com recibo) '
              'e Planos & Tabela de Propinas (valor, periodicidade, dia de vencimento e multa por atraso). O sistema bloqueia faturas duplicadas. '
              'No topo vê sempre o Total Pago, o Pendente (ainda por vencer) e o Total em Atraso (cobranças vencidas e não pagas, com o número de alunos em atraso); '
              'o filtro por estado (Todos, Pagos, Pendentes, Em atraso) mostra no rodapé da tabela os totais do que está visível. '
              'O botão PDF emite o Relatório Financeiro com o Resumo Financeiro (total pago, pendente, em atraso, em aberto e taxa de cobrança); o Excel e o Word incluem os mesmos totais. '
              'Os botões Pagamento de Matrículas, Gerar Mensalidades do Mês e Gerar Nova Inscrição de Exame estão em Alunos & Matrículas e só aparecem à Direcção e às Finanças (a Secretaria consulta). '
              'Cada um cria uma cobrança pendente por aluno activo com turma do âmbito escolhido (Classe → Turma, ou a escola inteira) e nunca repete a factura de um aluno: as referências são MATRIC-AAAA, AAAA-MM e EXAME-AAAA-1E ou 2E. '
              'No fim aparece o resultado (quantas foram geradas, quantas já existiam, o total em MZN e os alunos activos sem turma, que não são cobrados) e o botão verde Ver as cobranças geradas abre a lista já na referência criada. '
              'Em Alunos & Matrículas há também o botão escuro Ver as cobranças geradas (Direcção, Finanças e Secretaria): abre uma janela com as cobranças do ano lectivo e o filtro Todas, Matrículas, Mensalidades ou Inscrições de Exame (com a contagem de cada tipo), mais Referência, Classe, Turma e pesquisa por aluno; '
              'a janela tem os separadores Lista e Relatório por tipo (para cada tipo de cobrança: cobranças, alunos, facturado, pago, pendente, em atraso e taxa de cobrança, por referência e com o total geral) e os botões Exportar PDF e Exportar Excel, que levam o que está no ecrã com os filtros escolhidos; '
              'para liquidar e emitir recibos segue-se para Propinas & Mensalidades. '
              'Nessa página os filtros em cascata Tipo → Referência e Classe → Turma, a pesquisa por aluno ou matrícula e o estado mostram só o que interessa; a tabela mostra 100 linhas de cada vez (Mostrar mais) e os ficheiros PDF, Excel e Word levam todas as linhas filtradas. '
              'Cada geração fica registada na Auditoria de Operações. '
              'Numeração: o recibo é REC-AAAA-NNNNN (por exemplo REC-2026-00042) e só existe depois de o pagamento ser confirmado; cada escola numera de 1 em diante em cada ano, sem saltos nem repetições. '
              'Enquanto a cobrança não for paga tem a sua guia de cobrança GC-AAAA-NNNNN (documento «Guia de cobrança — NÃO PAGO», que não é recibo); na tabela o botão diz Guia nas cobranças por pagar e Recibo nas pagas. '
              'O recibo cabe sempre numa só página, mesmo com descrições ou nomes compridos. '
              'Para ficar com uma via e entregar a outra, use PDF em Duplicado (na janela do recibo, no botão com duas folhas da lista de cobranças ou na Central de Impressão, escolhendo o aluno): '
              'o mesmo recibo sai duas vezes na mesma folha A4, uma em cada metade, com a linha de corte ao meio; se pedir carimbo, as duas vias levam-no. '
              'A forma de pagamento (M-Pesa, e-Mola, POS, transferência ou numerário) é sempre escolhida por quem liquida ou comunica: não vem pré-seleccionada e sem ela o pagamento não é gravado; um recibo sem forma registada mostra «---». '
              'O duplicado é só da escola: no portal do aluno e do encarregado o recibo sai numa só via, numa página, e tudo o que o portal exporta sai sem carimbo e sem pergunta.'},
    {'id': 'notificar_sector_guia', 'destino': None, 'rotulo': None,
     'chaves': [' notificar', ' notificacao para outro sector', ' avisar o sector', ' botao notificar', ' campo bloqueado por outro departamento'],
     'titulo': 'Notificar o sector que tem de fazer o cadastro',
     'texto': 'Quando um campo ou uma operação está bloqueado porque falta um cadastro de outro sector, aparece o botão «Notificar» '
                 '(no aviso do campo, no Estado de Configuração e nos pagamentos). O sector que resolve vê o pedido ao entrar: janela, faixa no topo, '
                 '«Abrir página» e «Marcar como atendido». Quem envia não escreve texto: o sistema indica o que falta.'},
    {'id': 'contas_pagamento_guia', 'destino': 'contas-pagamento', 'rotulo': 'Abrir Contas de Pagamento',
     'chaves': [' contas de pagamento', ' conta da escola', ' contas da escola', ' conta bancaria', ' nib', ' numero mpesa da escola', ' numero emola', ' onde pagar'],
     'texto': 'Cada escola configura as suas contas em Finanças → Contas de Pagamento: numerário (e o local onde se paga), M-Pesa, e-Mola e contas bancárias, com o titular. Escrevem a Direcção e as Finanças. '
              'As contas gravadas ficam fechadas: carregue em Editar, altere e carregue em Actualizar (ou Cancelar). O e-Mola aceita números 86, 87 e 88. '
              'Ao liquidar, só se pode escolher uma forma configurada nesta página; sem nenhuma configurada o pagamento não é liquidado, e o portal mostra «Aguarde o cadastro das contas pela escola». '
              'Só o que for cadastrado aparece aos alunos e encarregados dessa escola, em As Minhas Propinas → Contas da escola. Nada é preenchido automaticamente: as contas do Super Admin servem apenas para as assinaturas das instituições.'},
    {'id': 'despesas', 'destino': 'despesas', 'rotulo': 'Abrir Receitas & Despesas',
     'chaves': [' registar despesa', ' aprovar despesa', ' folha de salario', ' patrimonio', ' receitas e despesas'],
     'texto': 'Receitas e despesas são registadas pelo Financeiro e aprovadas exclusivamente pelo Director da Escola (separação de funções: o Financeiro não aprova). '
              'No mesmo módulo processa-se a folha de salário mensal e regista-se o património da escola.'},
    {'id': 'modelos_documentos', 'destino': 'impressao', 'rotulo': 'Abrir a Central de Impressão',
     'chaves': [' importar modelo', ' modelo importado', ' modelo automatico', ' modelo de documento', ' modelos de documentos', ' modelo de recibo', ' modelo do recibo',
                ' modelo da ficha', ' modelo de matricula', ' modelo de certificado', ' modelo de declaracao', ' boletim de matricula', ' o nosso modelo', ' modelo da escola'],
     'texto': 'O Boletim de Matrícula sai numa única página, com o Tipo de Deficiência, se o aluno é repetente (e então só as disciplinas que vai frequentar) e a fotografia meio corpo quando existe; termina, depois das assinaturas, com a data e a hora em que foi processado; no cabeçalho saem o NUIT, o telefone, o email e a localização da escola; as assinaturas são as do Aluno/Encarregado, do Chefe da Secretaria e do Director, e por baixo do traço saem os nomes registados do Chefe da Secretaria e do Director. No recibo sai, do mesmo modo, o nome do Chefe da Secretaria. Ele, a Ficha do Aluno, o Recibo, a Declaração e o Certificado têm duas possibilidades: Automático (o modelo do SIGEIMA) ou Importado (o ficheiro Word ou PDF da própria escola). '
              'O botão Modelos está na Central de Impressão, em Alunos & Matrículas, em Certificados & Declarações e em Propinas (Modelo do recibo). Gerem-no a Direcção e a Secretaria; o Financeiro só o do recibo. '
              'Ao importar (até 5 MB), o sistema detecta os campos e fica logo configurado: mostra o que reconheceu e o que não reconheceu. Reconhece marcadores como {{nome_completo}} ou «Nome do pai», '
              'etiquetas seguidas de espaço em branco (Nome: ____), tabelas com a célula ao lado vazia, campos de formulário PDF e a tabela das disciplinas. '
              'Um PDF digitalizado (só imagem) não serve: importe o Word ou um PDF com texto. Pode Pré-visualizar, voltar ao Automático sem apagar o ficheiro, ou descarregar o modelo base em Word para ajustar. '
              'Um campo sem registo fica em branco no documento. O recibo importado só se usa em pagamentos confirmados; a guia por pagar é sempre a automática. Para a turma inteira use PDF ou ZIP.'},
    {'id': 'impressao', 'destino': 'impressao', 'rotulo': 'Abrir a Central de Impressão',
     'chaves': [' imprimir', ' impressao', ' boletim', ' ficha biografica', ' descarregar documento', ' exportar documento'],
     'texto': 'A Central de Impressão gera Boletim, Boletim de Matrícula (só PDF), Declaração com Notas, Certificado de Habilitações, Recibo, Ficha, Pauta, Pauta de Exames, Acta, Caderneta e Estatísticas, em PDF, Word ou Excel, '
              'individualmente ou em lote por turma. Os ficheiros descarregam-se como "Documento - Nome do aluno - Ano". É obrigatório ter um logótipo escolhido nas definições da escola.'},
    {'id': 'portal_aluno', 'destino': 'aluno-perfil', 'rotulo': 'Abrir O Meu Perfil',
     'chaves': [' portal do aluno', ' o meu perfil', ' espaco do aluno', ' ver as minhas notas', ' meu boletim'],
     'texto': 'O Espaço do Aluno tem o perfil com o Boletim de Matrícula em PDF (botão no próprio perfil, quando a Direcção Pedagógica o autorizar), as notas e o boletim (apenas os trimestres que a escola publicou), as faltas, o calendário, o horário, as propinas e o material escolar da classe. '
              'A média só aparece quando todas as disciplinas têm nota. O perfil mostra a deficiência do aluno (visual, auditiva, física/motora, intelectual, etc.; «Nenhuma» se não tiver). '
              'No portal só se exporta em PDF, e só se a Direcção Pedagógica autorizar (botão «PDF no Portal»: Sim/Não e lista dos documentos permitidos); com «Não» o botão PDF fica oculto.'},
    {'id': 'senhas', 'destino': 'usuarios-senhas', 'rotulo': 'Abrir Utilizadores & Permissões',
     'chaves': [' redefinir senha', ' redefino', ' redefinir', ' palavra passe', ' criar utilizador', ' bloquear utilizador', ' codigo de acesso', ' senha do professor'],
     'texto': 'Em Utilizadores & Permissões (só a Direcção: Administrador e Director) o sistema gera as contas em falta (direcção, professores, directores de turma e alunos), '
              'mostra os códigos de acesso, redefine palavras-passe esquecidas e bloqueia ou desbloqueia utilizadores. Os códigos de acesso não são visíveis à Secretaria, ao DAP nem aos professores: '
              'quem esqueceu a senha deve pedir a redefinição à Direcção. Os dados de contratação da escola (plano, pacote, estado e bloqueio) só o Super Admin altera.'},
    {'id': 'plano_da_escola', 'destino': 'assinatura-escola', 'rotulo': 'Abrir Assinatura do Sistema',
     'chaves': [' como funciona o plano', ' como funcionam os planos', ' o que muda com o plano', ' funcionalidade bloqueada', ' pagina bloqueada', ' o que acontece quando o plano expira', ' o que acontece quando expira'],
     'texto': 'Tudo o que a escola vê e usa depende do plano (pacote) que subscreveu: o menu só mostra as páginas incluídas e, numa página fora do plano, o sistema explica o que ela faz e em que planos está, e a Direcção pode carregar em «Pedir mudança de plano». '
              'O núcleo oficial do MEC (alunos, turmas, caderneta, pautas e certificados) está sempre incluído. '
              'Quando a subscrição expira: dentro da tolerância tudo funciona com aviso; passada a tolerância a escola fica automaticamente INACTIVA (estado «Expirada») e só em VISUALIZAÇÃO: consulta-se no ecrã, mas não se cadastra, edita, elimina, importa, exporta, descarrega nem imprime (nenhum PDF, Excel ou Word). '
              'A Direcção continua a poder submeter o comprovativo de pagamento; assim que a renovação é confirmada, a escola volta a funcionar por inteiro. '
              'Se a subscrição for cancelada, o acesso fica bloqueado. O sistema avisa a Direcção 15, 7 e 3 dias antes de a fatura vencer e quando um limite do plano (alunos, professores, turmas, disciplinas) passa dos 80%.'},
    {'id': 'quem_ve_o_que', 'destino': None,
     'chaves': [' quem ve ', ' nao consigo ver as notas', ' nao vejo a turma', ' acesso negado', ' o meu perfil nao tem acesso', ' nao tenho acesso a pauta', ' porque nao vejo'],
     'texto': 'O que cada perfil vê dentro da escola: o professor só vê alunos, notas, boletins e pautas das turmas onde está alocado ou é director de turma, '
              'e só os seus sumários, horário e ocorrências; o financeiro vê propinas, recibos e transacções, mas não notas nem pautas; '
              'a secretaria consulta notas e pautas e emite boletins e certificados; os totais financeiros só aparecem à Direcção, à Secretaria e às Finanças. '
              'Se uma turma ou um aluno não aparece, peça à Direcção Pedagógica que confirme a sua alocação em Atribuição & Docentes.'},
    {'id': 'parametros_gerais_guia', 'destino': 'escola', 'rotulo': 'Abrir Definições da escola',
     'chaves': [' parametros gerais', ' prazo de alerta', ' prazo das transferencias', ' alerta de transferencias', ' tamanho dos anexos', ' anexos da transferencia', ' maximo de anexos', ' limite de anexos'],
     'texto': 'Em Definições da escola, no cartão «Parâmetros gerais», a Direcção define valores que antes eram fixos: o prazo em dias para alertar transferências pendentes (por omissão 7), '
              'o tamanho máximo de cada anexo de transferência em MB (por omissão 5), o máximo de anexos por processo (por omissão 5) e a faixa de idades das estatísticas (mínima 11 e máxima 25 por omissão: '
              'idades abaixo da mínima agrupam-se em «≤ mínima» e acima da máxima em «≥ máxima» nos mapas de início do ano). Deixe o campo vazio para voltar ao padrão e use «Guardar parâmetros». '
              'A nota mínima de aprovação e o máximo de disciplinas negativas definem-se em Regras Pedagógicas.'},
    {'id': 'administradores_escolas_guia', 'destino': 'administradores-escolas', 'rotulo': 'Abrir Administradores das Instituições',
     'chaves': [' administradores das instituicoes', ' administrador da escola', ' administradores das escolas', ' cadastrar administrador', ' eliminar administrador', ' editar administrador'],
     'texto': 'Em Administradores das Instituições (exclusivo do Super Administrador) gere os administradores de cada escola: use «Novo administrador» para registar (instituição, nome, telefone e e-mail), o lápis para editar, o botão de pessoa para desactivar ou reactivar e o caixote para eliminar. Filtre por instituição, estado ou pesquisa; a lista é paginada. '
              'O código de acesso é «código da escola.nº de ordem» e a senha inicial é aleatória (formato XXXX-XXXX), que a Direcção consulta no Cofre. Uma instituição nunca fica sem administrador: o último não se elimina nem se desactiva. O nome do administrador passa para os documentos oficiais da escola.'},
    {'id': 'logotipos_guia', 'destino': 'escola', 'rotulo': 'Abrir Definições da escola',
     'chaves': [' logotipo', ' emblema', ' marca de agua', ' marca d agua', ' identidade visual', ' importar logo'],
     'texto': 'Cada instituição tem os seus próprios logótipos e emblemas; nenhuma vê ou usa os de outra. Em Definições & Logótipo (escolha o Ano Lectivo e Buscar) importe uma ou várias imagens (PNG, JPG ou WebP até 2 MB, '
              'no máximo 12; prefira PNG de fundo transparente). Em cada imagem, «Utilizar…» permite: em todos os documentos; em documentos específicos (marque quais); só como marca de água; marca de água e documentos (marque quais); '
              'marca de água no sistema (o fundo dos ecrãs da sua instituição); marca de água no sistema e em documentos (marque quais); retirar de todos. '
              'O fundo predefinido dos ecrãs é o logótipo do SIGEIMA; só muda se a sua instituição escolher outra imagem ou nenhuma. Só há uma imagem de cada vez como marca de água do sistema; a última linha da tabela, «Sistema (fundo dos ecrãs)», mostra qual é e deixa mudá-la ou voltar ao fundo predefinido. '
              'A tabela «Documento» mostra o que sai em cada um e deixa mudar um de cada vez, incluindo o Emblema Nacional ou «Sem marca». O olho ao lado de cada documento descarrega uma amostra em PDF (sem alunos nem notas) para ver o cabeçalho e a marca de água antes de emitir. Tudo fica gravado na hora e vale para os documentos emitidos a seguir. '
              'A marca de água só sai em PDF; as folhas de resposta nunca a levam, por causa da leitura óptica; em pautas, listas, guias, termos, fichas e mapas só aparece se a escolher. '
              'Ao eliminar uma imagem, os documentos que a usavam voltam ao Emblema Nacional.'},
    {'id': 'moldura_documentos_guia', 'destino': 'escola', 'rotulo': 'Abrir Definições da escola',
     'chaves': [' moldura', ' borda dos documentos', ' bordas dos documentos', ' borda do certificado', ' borda externa', ' losangos', ' margem dos documentos', ' linha a volta do documento', ' documentos com moldura', ' tirar a moldura', ' pôr moldura'],
     'texto': 'Os documentos oficiais em PDF podem sair com a moldura «Losangos»: uma linha exterior fina, uma faixa de pequenos losangos azuis e uma linha interior ainda mais fina, '
              'toda em azul institucional, desenhada em vectores (fica nítida ao imprimir e na fotocópia a preto e branco). '
              'Quem escolhe os documentos que a levam é a Direcção da escola, em Definições & Logótipo (escolha o Ano Lectivo e Buscar): na tabela «Documento», a coluna «Moldura (PDF)» tem uma caixa por documento '
              '(pautas, actas, cadernetas, boletins, declarações, certificados, termos de exame, fichas, recibos, guias, listas e mapas estatísticos); marque os que a devem levar, ou use a caixa do cabeçalho da coluna para marcar ou desmarcar todos. '
              'Fica gravado na hora e vale para os documentos emitidos a seguir; o olho ao lado de cada documento descarrega uma amostra que já mostra a escolha. '
              'Sem escolha, levam moldura a acta, a caderneta, o boletim, a declaração e o certificado; o recibo (normal e em duplicado) e os restantes saem sem ela. '
              'A moldura nunca toca no texto nem nas tabelas: em documentos de margens estreitas (como as pautas), o conteúdo dessa página reduz-se um pouco para caber dentro dela. '
              'A folha de resposta nunca leva moldura, por causa da leitura óptica, e os ficheiros Excel e Word não são afectados.'},
    {'id': 'cor_titulo_documentos_guia', 'destino': 'escola', 'rotulo': 'Abrir Definições da escola',
     'chaves': [' cor do titulo', ' cor dos titulos', ' cor da barra do titulo', ' barra do titulo', ' barra de titulo', ' cor da barra', ' mudar a cor do titulo', ' cor dos documentos', ' cor da folha de resposta', ' cor da grelha de respostas', ' cor do cabecalho da tabela'],
     'texto': 'Cada instituição pode escolher a cor da barra de título dos seus documentos em PDF e Excel (por exemplo, a barra «GRELHA DE RESPOSTAS» da folha de resposta, o cabeçalho das tabelas das pautas, actas, cadernetas, boletins e listas). '
              'Quem escolhe é a Direcção da escola, em Definições & Logótipo (escolha o Ano Lectivo e Buscar): na tabela «Documento», a coluna «Cor do título (PDF e Excel)» tem um quadradinho de cor por documento, por isso cada documento pode ter a sua própria cor; '
              'o quadradinho do cabeçalho da coluna aplica a mesma cor a todos de uma vez. Ao lado da cor aparece uma seta para repor a cor de origem desse documento, e o botão «Repor as cores de título» repõe todos. '
              'Fica gravado na hora e vale para os documentos emitidos a seguir; o olho ao lado de cada documento descarrega uma amostra que já mostra a cor. '
              'O título é escrito a branco, por isso cores demasiado claras (amarelo, cinzento claro…) são recusadas: escolha uma cor mais escura. '
              'Sem escolha, mantém-se o azul de origem. Na folha de resposta a leitura óptica continua exacta com qualquer cor permitida; o Word não é afectado.'},
    {'id': 'direccao_escola_guia', 'destino': 'escola', 'rotulo': 'Abrir Definições da escola',
     'chaves': [' direccao da escola', ' adicionar director', ' editar director', ' director adjunto', ' outro director', ' director pedagogico', ' adicionar chefe da secretaria'],
     'texto': 'Em Definições da escola, no cartão «Direcção da Escola», vê todos os membros da Direcção (Director da Escola, Directores Adjuntos, Directores Pedagógicos e Chefe da Secretaria). '
              'Use o lápis para editar nome, telefone e e-mail; use «Adicionar» para registar o Director Pedagógico ou a Chefe da Secretaria (são os únicos cargos que o Director da Escola cadastra; o Director Adjunto Pedagógico é o Director Pedagógico, sem diferença) e o botão de pessoa para desactivar ou reactivar. '
              'O Director titular não pode ser desactivado e só pode haver um Chefe da Secretaria activo. O código de acesso é «código da escola.nº de ordem» e a senha inicial é aleatória (formato XXXX-XXXX), que a Direcção consulta no Cofre. '
              'O nome de cada titular passa automaticamente para os documentos oficiais. O Super Administrador faz o mesmo em Editar Escola, no separador Direcção. O contacto de cada membro da Direcção é pessoal: nunca é o contacto da instituição, que se regista à parte no cadastro da escola (Contacto da Instituição).'},
    {'id': 'funcionarios_secretaria_guia', 'destino': 'funcionarios-secretaria', 'rotulo': 'Abrir Funcionários da Secretaria',
     'chaves': [' funcionarios da secretaria', ' funcionario da secretaria', ' cadastrar funcionario', ' chefe da secretaria', ' administrativo da secretaria', ' funcoes da secretaria'],
     'texto': 'Os funcionários são cadastrados pela Secretaria (Chefe da Secretaria e funcionários da Secretaria): docentes em Cadastro de Professores e não docentes aqui, em Funcionários da Secretaria. O Director da Escola cadastra apenas o Director Pedagógico e a Chefe da Secretaria (em Direcção da Escola); a Direcção só consulta esta lista e exporta o PDF ou Excel. '
              'Em Funcionários da Secretaria cadastra os funcionários da Secretaria e a função de cada um '
              '(Chefe da Secretaria, Administrativo, Escriturário, Arquivista, etc.); a Secretaria pode ter um ou mais funcionários. Cada funcionário recebe um código de acesso no formato «código da escola.nº de ordem» (ex.: 03029924.1) e a senha inicial é o número de telefone (ou, sem telefone, o código de acesso), que pode mudar quando quiser. '
              'Só pode haver um Chefe da Secretaria activo (o nome dele passa para os documentos oficiais). Pode editar, desactivar e reactivar funcionários; filtre por função e estado. '
              'O formulário pede a ficha completa: nome, género, data de nascimento, naturalidade, filiação (pai e mãe), categoria, área de formação, NUIT (9 dígitos), deficiência e fotografia (opcional). '
              'Os botões PDF e Excel, no topo da página, exportam a lista de funcionários com os filtros que estiver a usar (função, estado e pesquisa); o código de acesso e a fotografia nunca saem no documento.'},
    {'id': 'prontidao_guia', 'destino': 'prontidao', 'rotulo': 'Abrir o Estado de Configuração',
     'chaves': [' estado de configuracao', ' prontidao', ' esta tudo configurado', ' tudo configurado', ' o que falta configurar', ' o que falta para funcionar',
                ' sistema pronto', ' sector pronto', ' escola pronta', ' etapas de configuracao', ' configuracao incompleta', ' por onde comecar',
                ' o que devo configurar', ' pronto a funcionar'],
     'texto': 'Em Estado de Configuração (Direcção, Sector Pedagógico, Secretaria e Finanças) o sistema verifica sozinho, com os registos reais da escola, se tudo o que o seu sector precisa está configurado. '
              'Cada sector tem uma lista de etapas pela ordem de trabalho: as obrigatórias decidem se o sector está pronto a funcionar; as recomendadas são avisos que não o impedem. '
              'Cada etapa mostra o estado (Concluído, Incompleto ou Em falta), o que falta, os passos numerados para resolver e um botão que abre a página certa. '
              'Se a etapa depende de outro sector, em vez do botão aparece «Aguarde ... pelo Sector Pedagógico / pela Secretaria / pela Direcção da Escola», e uma etapa que depende de outra ainda por fazer indica «Complete primeiro ...». '
              'No Sector Pedagógico a ordem é: os prazos de lançamento de notas, depois o Plano Curricular por completo (catálogo de disciplinas, classes, disciplinas de cada classe, Áreas/Secções e disciplinas por Área), depois as Definições de Regras Pedagógicas (aprovação, transição, admissão ao exame e júris), e só depois turmas, professores, horários, calendário e exames. Na faixa do guia, a linha «Etapas deste sector» mostra todas as páginas a configurar, com o que falta em cada uma: pode carregar, por exemplo, em «Plano Curricular» sem concluir primeiro a etapa actual; o guia continua a partir daí e no fim volta ao que ficou. O Director vê os quatro sectores e um resumo com a percentagem de cada um; o Financeiro vê as Finanças (propinas, cobranças e envio de mensagens); o DAP vê o Sector Pedagógico; a Chefe da Secretaria e os funcionários da Secretaria vêem a Secretaria. '
              'Só entram as etapas de páginas incluídas no plano da escola. O número de etapas por concluir aparece no menu e, ao entrar no sistema, abre uma janela com o resumo de cada sector: «Configurar agora» inicia a configuração guiada e «Mais tarde» adia (volta passados 30 minutos, enquanto houver etapas obrigatórias por concluir). '
              'Na configuração guiada o sistema abre a página da primeira etapa que pode resolver e mantém no topo de todas as páginas uma faixa com o que falta e os passos; '
              'quando grava e a etapa fica concluída, o sistema avisa e propõe logo a seguinte (também pode carregar em «Já fiz: verificar e avançar») («Saltar esta etapa» e «Sair do guia» também estão lá), até aparecer «Configuração concluída». '
              'O botão Verificar de novo actualiza o estado depois de resolver uma etapa.'},
    {'id': 'sintese_guia', 'destino': 'sintese', 'rotulo': 'Abrir o Dashboard',
     'chaves': [' dashboard do portal', ' meu dashboard', ' graficos do portal', ' sintese do portal', ' sintese', ' resumo do portal', ' resumo do meu portal', ' resumo de tudo', ' relatorio do portal'],
     'texto': 'O Dashboard resume num só ecrã, com gráficos e números reais, todas as páginas do seu portal: quantas áreas tem, o que merece atenção (a vermelho) e o que ainda não tem registos. '
              'Nos portais do Sector Pedagógico, Professor, Aluno/Encarregado e Super Admin é a primeira página; na Direcção, Secretaria e Finanças aparece no Painel, por baixo dos cartões e gráficos. '
              'O Super Admin pode escolher uma instituição para ver os utilizadores por perfil e os pagamentos da assinatura do sistema. Escolha o ano lectivo e clique em Buscar (o Super Admin não precisa de ano). Cada cartão abre a respectiva página e o botão Imprimir tira o relatório. '
              'Só aparecem as páginas que o seu perfil e o plano da escola permitem.'},
    {'id': 'guias_marcha_guia', 'destino': 'guias-marcha', 'rotulo': 'Abrir Guias de Marcha',
     'chaves': [' guia de marcha', ' guias de marcha', ' guia de ferias', ' guia de orientacao', ' guia de servico', ' emitir guia de marcha'],
     'texto': 'Em Guias de Marcha (portal da Secretaria) emite em PDF as guias dos funcionários (docentes, Secretaria e Direcção). '
              'Escolha o tipo (Férias, Transferência, Orientação, Missão de serviço, Formação, Consulta médica, Licença, Apresentação ou Outro), ajuste o motivo (o texto a seguir a «Segue») e preencha as datas; destino, transporte e observações são opcionais; datas vazias saem em branco para preencher à mão. '
              'A guia segue o modelo oficial: «Guia de Marcha nº___/SIGLA/___/ano», texto da licença ou motivo, datas de partida e regresso, e a assinatura com a categoria por baixo do nome (=Técnico=). A categoria da Chefe da Secretaria regista-a o Director em Definições da escola, no cartão Direcção da Escola. '
              'Em «Grupo» e «Para quem» indique se as guias são para todos ou só para funcionários escolhidos (pesquise o nome e assinale). '
              'Em «Guias por página» escolha 1, 2, 3, 4 ou 6 (com 1, cada guia ocupa uma página A4; há tracejado de corte). «N.º da 1.ª guia» numera as guias em sequência; vazio deixa o número para preencher à mão. '
              'A única assinatura é a da Chefe da Secretaria e, ao exportar, escolhe-se se saem com o carimbo da escola. '
              'A guia de transferência de um aluno é outra: emite-se em Guias de Transferência & Anulação.'},
    {'id': 'categorias_deficiencias_guia', 'destino': 'categorias-deficiencias', 'rotulo': 'Abrir Categorias e Deficiências',
     'chaves': [' categorias e deficiencias', ' cadastrar categoria', ' nova categoria', ' tipos de deficiencia', ' categorias dos funcionarios', ' categoria profissional'],
     'texto': 'Em Categorias e Deficiências (exclusivo da Direcção da Escola) a Direcção gere as listas usadas nas fichas dos funcionários da Secretaria e dos professores. '
              'As categorias arrancam com Auxiliar, Técnico, Assistente Técnico, Técnica em Administração Pública, Gestor em Administração Pública (Secretaria) e DN4, DN3, DN2, DN1, Especialista de Educação (Professores); '
              'pode acrescentar outras e indicar se se aplicam à Secretaria, aos Professores ou a Ambos. Nas deficiências pode acrescentar tipos (ex.: Autismo). Nada se apaga: desactiva-se, e o que já foi usado nas fichas mantém-se.'},
    {'id': 'cadastro_professores_guia', 'destino': 'cadastro-professores', 'rotulo': 'Abrir Cadastro de Todos os Professores',
     'chaves': [' cadastro de professores', ' cadastrar professor', ' ficha do professor', ' registar professor', ' cadastro de todos os professores'],
     'texto': 'Em Cadastro de Todos os Professores (Secretaria) regista e edita a ficha completa de cada professor: nome, género, data de nascimento, naturalidade, filiação, categoria (carreira), área de formação, NUIT, deficiência e fotografia (opcional). '
              'O código de acesso do professor é gerado pelo sistema («código da escola.nº de ordem», ex.: 03029924.2, onde o número depois do ponto é a ordem de cadastramento) e a senha inicial é o número de telefone (ou, sem telefone, o código de acesso), que ele pode mudar quando quiser. Filtre por categoria e estado, ou pesquise por nome, código ou NUIT. A atribuição de turmas e disciplinas é da Direcção Pedagógica.'},
    {'id': 'auditoria', 'destino': 'auditoria', 'rotulo': 'Abrir a Auditoria',
     'chaves': [' auditoria', ' quem alterou', ' quem lancou', ' trilha', ' log de acesso', ' registo de acessos'],
     'texto': 'A Auditoria de Operações (Direcção da Escola) regista notas lançadas ou alteradas, pagamentos, transferências e alterações cadastrais, com filtros por data, utilizador e acção e o antes/depois. '
              'O registo de acessos (sessões, tentativas inválidas) está em Acessos, para o Administrador.'},
    {'id': 'assinatura_guia', 'destino': 'assinatura-escola', 'rotulo': 'Abrir Assinatura do Sistema',
     'chaves': [' renovar assinatura', ' pagar assinatura', ' fatura da assinatura', ' comprovativo da assinatura'],
     'texto': 'Em Assinatura do Sistema (Administrador e Director) vê o estado da subscrição, o plano, o próximo vencimento e as faturas, e envia o comprovativo de pagamento. '
              'Pode pagar por M-Pesa, e-Mola ou transferência bancária (Millennium BIM e BCI), com validação pelo SuperAdmin.'},
    {'id': 'gateway', 'destino': 'prompt-gateway', 'rotulo': 'Abrir o Gateway SMS',
     'chaves': [' enviar sms', ' sms', ' whatsapp', ' ussd', ' reconciliacao', ' gateway'],
     'texto': 'O Gateway (SMS e Pagamentos) permite enviar mensagens por SMS (telemóvel Android da escola), por WhatsApp (link direto) ou em modo de teste, a destinatários manuais, por turma ou a quem tem propinas pendentes, '
              'com modelos prontos (propina, recibo, convocatória, falta, pautas). Também reconcilia os SMS de M-Pesa/e-Mola sem duplicar referências.'},
    {'id': 'material', 'destino': 'material-escolar', 'rotulo': 'Abrir Material Escolar',
     'chaves': [' carregar material', ' publicar material', ' biblioteca digital', ' manual escolar'],
     'texto': 'A Biblioteca Digital de Material Escolar guarda manuais, fichas e planos organizados por classe. Aceita ficheiros até 15 MB (PDF, DOCX, XLSX, PPTX, imagens) ou ligações externas, com permissões por perfil.'},
    {'id': 'nome_endereco', 'destino': 'dashboard', 'rotulo': 'Abrir o Início',
     'chaves': [' sigeima', ' novo nome', ' mudou de nome', ' novo endereco', ' endereco do sistema', ' sigesaas'],
     'texto': 'O sistema chama-se SIGEIMA — Sistema Informático de Gestão Escolar Integrada e Monitoria Académica. '
              'O endereço oficial é https://sigeima.duckdns.org/. O endereço anterior foi desligado: um documento com QR impresso antes da mudança verifica-se escrevendo o código no novo endereço, ou reimprime-se; '
              'para usar o novo endereço abra-o no navegador, inicie a sessão e volte a instalar a aplicação.'},
    {'id': 'justificar_falta', 'destino': 'presencas', 'rotulo': 'Abrir Presenças dos Alunos',
     'chaves': [' justificar falta', ' justificar uma falta', ' justificacao de falta', ' pedir justificacao', ' anular justificacao'],
     'texto': 'Cada falta vale 1 (aula simples) ou 2 (aula dupla). O aluno ou encarregado pode pedir a justificação de uma falta injustificada; quem decide é a secretaria/direcção, indicando disciplina, trimestre, '
              'quantidade de faltas e motivo (as mais antigas são abatidas primeiro e a justificação pode ser anulada). As faltas efectivas são as marcadas menos as justificadas.'},
    {'id': 'registar_presencas', 'destino': 'presencas', 'rotulo': 'Abrir Presenças dos Alunos',
     'chaves': [' registar presenca', ' registo presenca', ' registo de presenca', ' marcar presenca', ' registar faltas', ' lancar faltas', ' tipo de aula'],
     'texto': 'O professor regista as presenças em Presenças dos Alunos: escolha o Ano Lectivo e Buscar, depois Classe → Secção/Área → Turma → Disciplina → Data, indique se a aula é simples ou dupla e marque Presente, '
              'Falta justificada, Falta injustificada ou Atraso. Não se aceitam datas futuras e o professor só vê as suas turmas e disciplinas.'},
    {'id': 'transferencia', 'destino': 'transferencias', 'rotulo': 'Abrir Transferências & Anulações',
     'chaves': [' transferencia', ' transferir', ' anular matricula', ' anulacao de matricula', ' guia de transferencia'],
     'texto': 'A Secretaria abre o processo (saída, entrada ou anulação de matrícula) escolhendo o aluno, o motivo e anexando o pedido do encarregado; confirma-se a quitação (biblioteca, material, documentos e propinas em aberto) '
              'e o Director homologa ou rejeita. A homologação emite a Guia de Transferência (GT-AAAA-NNNN) ou a Declaração de Anulação (DA-AAAA-NNNN), com QR de verificação e o emblema/logótipo da escola no topo (sem logótipo escolhido em Identidade Visual o documento não é emitido). '
              'Só alunos activos e sem outro processo pendente.'},
    {'id': 'comunicados', 'destino': 'comunicados', 'rotulo': 'Abrir Comunicados',
     'chaves': [' publicar comunicado', ' publicar um comunicado', ' publico um comunicado', ' criar comunicado', ' enviar circular', ' fazer um aviso'],
     'texto': 'Em Comunicados publicam-se circulares e avisos com público-alvo (todos, professores, alunos, encarregados ou secretaria), com publicação supervisionada pela Direcção e pelo DAP.'},
    {'id': 'horarios', 'destino': 'horarios', 'rotulo': 'Abrir Horários',
     'chaves': [' criar horario', ' elaborar horario', ' aprovar horario', ' grelha de horario', ' gerar horario', ' gerar horarios',
                ' actualizar horario', ' publicar horario', ' exportar horario', ' imprimir horario', ' horario em pdf',
                ' horario com aulas duplas', ' configurar aulas duplas', ' carga horaria dos professores', ' exportar carga horaria'],
     'texto': 'Em Horários, o Director Pedagógico ou a Direcção: 1) em Turnos e aulas define dias, hora de entrada, duração, tempos por dia e intervalos; '
              '2) em Disponibilidade marca quando cada professor não pode leccionar; 3) carrega em Verificar; 4) Gerar cria um rascunho sem choques e Actualizar mantém o que está válido '
              '(as aulas fixadas com o alfinete não se movem; no rascunho move-se uma aula clicando nela e depois no destino); 5) o Director carrega em Aprovar e publicar. '
              'A carga de cada disciplina é o número de tempos por semana definido no Plano Curricular. '
              'Os tempos saem em aulas duplas (3 = 2+1, 4 = 2+2, 5 = 2+2+1), em dias diferentes; em Aulas duplas pode-se escolher aulas simples por classe e disciplina. '
              'Carga horária PDF e Excel (Direcção e área pedagógica) lista cada professor com disciplina, classe, turma, tempos por semana, o que está no horário (aprovado ou rascunho, conforme a Versão) e o total. '
              'A Secretaria consulta e exporta em PDF e Excel; o professor vê o seu horário completo '
              'e o aluno o da sua turma, ambos em PDF. Quando o horário aprovado muda, os portais afectados recebem o aviso «Horário actualizado».'},
    {'id': 'plano_alunos', 'destino': 'plano-alunos', 'rotulo': 'Abrir Plano de Alunos e Turmas',
     'chaves': [' plano de alunos', ' previsao de alunos', ' prever alunos', ' prever o numero de alunos', ' alunos do proximo ano',
                ' alunos para o ano seguinte', ' prever turmas', ' numero de turmas do proximo ano', ' plano de turmas'],
     'texto': 'Em Plano de Alunos e Turmas (só a Direcção) prevê-se o ano seguinte por classe, género e, no 2.º Ciclo, por Secção / Área, com o número de turmas, salas e professores. '
              'Em cada classe: transitam os aprovados da classe anterior, repetem os reprovados e entram os novos ingressos, descontado o abandono. Quem já tem resultado lançado conta por ele; '
              'os restantes pela taxa da classe (resultados lançados dos últimos 3 anos; sem eles, as cadernetas; sem elas, a média da escola; sem nada, 100 %, assinalado «Sem histórico»). '
              'Em Ajustes a Direcção muda a aprovação, o abandono, os novos ingressos, os alunos por turma e a repartição por área (campo vazio = valor calculado, mostrado a cinzento), '
              'carrega em Calcular, depois em Guardar e Aprovar. Os cenários Prudente e Elevado variam os novos ingressos em 10 % e a aprovação em 5 pontos. '
              'Turmas = previstos a dividir pelos alunos por turma, arredondado para cima, sem misturar áreas. Os pedidos de inscrição online do ano previsto (pendentes ou aprovados) são o mínimo de alunos novos: não se somam à estimativa pelo histórico e ficam na Secção / Área pedida; um valor de Novos escrito em Ajustes prevalece. Contam os pedidos do ano lectivo previsto: a Direcção escolhe-o em Inscrições Online → Período de inscrições. Exporta em PDF e Excel, e no ano planeado mostra Previsto × Real.'},
    {'id': 'sumarios', 'destino': 'sumarios', 'rotulo': 'Abrir Planos de Aula & Sumários',
     'chaves': [' plano de aula', ' planos de aula', ' sumario', ' sumarios'],
     'texto': 'Em Planos de Aula & Sumários o professor submete planos quinzenais ou mensais e regista o sumário diário de cada aula por disciplina e turma; a revisão e o parecer são do DAP. '
              'Para preparar o plano de uma lição e descarregá-lo em Word e PDF, use o ecrã Planos de Aula (Word e PDF).'},
    {'id': 'docentes_planos_de_aula', 'destino': 'planos-de-aula', 'rotulo': 'Abrir Planos de Aula (Word e PDF)',
     'chaves': [' cadastrar docente', ' docente dos planos', ' docentes com acesso', ' pacote de planos', ' pagamento de planos',
                ' comprar planos', ' saldo de planos', ' gerar plano pelo tema', ' plano automatico', ' eliminar plano', ' apagar plano'],
     'texto': 'O Super Administrador cadastra em Planos de Aula (Word e PDF) → Docentes com acesso próprio: província, distrito, escola (escolhida na lista das cadastradas nesse distrito, ou escrita), nome, género, contacto e, se quiser, e-mail. O sistema gera o código (DOC.n) e a senha inicial, que o docente pode trocar no botão «Palavra-passe» (não é obrigatório). '
              'Esse docente entra pelo ecrã normal de início de sessão e só vê a página dos planos: escolhe disciplina, classe, tipo de aula (Nova ou Continuação), turma(s) (opcional), duração (45\' ou 90\'), se quiser o máximo de páginas (até 30; a IA encurta os textos para se aproximar dele), escreve o tema e o resto do plano é gerado automaticamente, em Word e PDF. '
              'O plano sai em poucos segundos e as figuras de equações são calculadas com os valores do Exemplo 1; reveja as contas antes de usar. Cada plano gerado tem o botão «Eliminar» (o plano eliminado continua a contar no saldo). Cada plano gerado gasta 1 plano do saldo (um que falhe não gasta). Sem planos no saldo, «Gerar plano» diz o motivo e abre os pacotes; o Super Administrador atribui planos no botão «Planos» do docente. Os pacotes (quantos planos, por quanto em MZN) e as instruções de pagamento definem-se em «Pacotes e instruções de pagamento». O docente envia a referência e o Super Administrador confirma em «Pagamentos», ou regista planos directamente no botão «Planos» do docente. '
              'A geração automática só funciona com a IA activada no servidor; o que sai deve ser revisto pelo docente antes de usar.'},
    {'id': 'planos_de_aula_documento', 'destino': 'planos-de-aula', 'rotulo': 'Abrir Planos de Aula (Word e PDF)',
     'chaves': [' plano de aula em word', ' plano de aula em pdf', ' gerar plano de aula', ' descarregar plano de aula', ' funcao didactica', ' funcoes didacticas',
                ' momentos da aula', ' bilhete de saida', ' gabarito do professor', ' plano de licao'],
     'texto': 'O Super Administrador tem a entrada «Planos de Aula (Word e PDF)» no seu painel: escolhe a Escola, depois Classe → Turma (ou «Sem turma») → Disciplina do cadastro dessa escola, e o documento sai com o nome da conta dele. '
              'Em Planos de Aula (Word e PDF) o professor escolhe Classe → Turma → Disciplina, escreve o Tema, escolhe a duração (45\' ou 90\') e o tipo de aula (Nova ou Continuação), se quiser a lição n.º e o máximo de páginas, e carrega em «Gerar plano»: a IA escreve tudo o resto e saem o Word e o PDF. Sai em poucos segundos (nunca mais de 45). O botão «Eliminar» de cada plano seu apaga o plano e os documentos emitidos, depois de confirmar. '
              'O texto gerado pode ser revisto em «Rever o texto gerado (opcional)»; «Gerar de novo» substitui-o. Se a IA não estiver activada, os campos preenchem-se à mão. '
              'Em «Máx. de páginas» escolhe o tamanho do plano (vazio = sem limite); se o documento passar o limite, a emissão é recusada e diz quantas páginas tem. '
              'O plano tem 4 momentos: Introdução e Motivação; Mediação e Assimilação; Domínio e Consolidação; Controle e Avaliação. '
              'Estes 4 são obrigatórios; o professor pode acrescentar outras funções didácticas (até 8 no total) e retirar as que acrescentou. Os minutos têm de somar a duração: o indicador fica verde quando somam. '
              'O Word e o PDF saem no formato dos planos-modelo: folha ao alto, cabeçalho em duas colunas, tabela das funções didácticas com os intervalos de tempo, '
              'resumo em subsecções com figura ao lado, exemplos em «Dados | Fórmula e resolução», prática, desafio, bilhete, TPC, gabarito e nota ao docente, para qualquer disciplina, tema e classe. '
              'Para escrever: no resumo, cada linha «## 1. Título» abre uma subsecção (e recebe uma figura); «| a | b |» faz um quadro (também dentro da resolução de um exemplo); '
              'as equações escrevem-se entre $…$ (na frase) ou $$…$$ (sozinhas) e saem sempre na vertical; fracções ou potências escritas em linha impedem a emissão. '
              'As figuras são escolhidas pelo tema e pela disciplina (gráficos, recta real, circuitos, formas, esquemas, mapa de conceitos) e levam legenda. '
              'Depois preencha o Resumo, de 4 a 10 exemplos resolvidos (pelo menos 1 marcado «Problema do quotidiano»), de 4 a 15 exercícios e de 1 a 8 problemas do quotidiano, '
              'o Desafio, o Bilhete de Saída, o TPC, o Gabarito e a Nota Metodológica. '
              'As fórmulas escrevem-se entre $...$ (ou $$...$$ em linha própria), por exemplo $$x=\\frac{b}{a}$$, e saem em formato de livro; fracções escritas em linha são recusadas. '
              '«Emitir Word e PDF» cria uma versão que já não muda; os ficheiros descarregam-se com ou sem carimbo. O nome do professor vem sempre da conta: se estiver incompleto, peça à administração para o corrigir. '
              'O rascunho por inteligência artificial, quando disponível, tem de ser revisto pelo professor. A Direcção e o DAP consultam os planos e gerem o catálogo de disciplinas.'},
    {'id': 'percurso', 'destino': 'percurso', 'rotulo': 'Abrir Percurso & Matrícula por Ano',
     'chaves': [' percurso do aluno', ' renovar matricula', ' renovacao de matricula', ' matricula provisoria', ' matricula por ano', ' nao transita', ' lancar resultado',
                ' resultado da classe', ' concluinte', ' fecha o ciclo', ' certificado bloqueado', ' historico do aluno', ' aprovacoes de anos anteriores'],
     'texto': 'Em Percurso & Matrícula por Ano procure o aluno pelo código ou por Classe → Turma → Aluno. Vê o percurso ano a ano, renova a matrícula e lança o resultado (Transita/Não transita, ou Aprovado/Reprovado nas classes com exame). '
              'O código do aluno é sempre o mesmo. Sem resultado lançado, a renovação fica Provisória e reserva lugar na classe actual e na seguinte; com o resultado, passa a Definitiva e coloca-se numa turma. '
              'As aprovações de anos anteriores, transferência ou dispensa registam-se na ficha com o documento comprovativo. «Sem resultado» lista quem falta, «Vagas» mostra os lugares do ano seguinte e '
              '«Ciclos e certificado» define o ciclo, a classe seguinte e se contam recurso e dispensa. Um resultado corrigido não apaga o anterior.'},
    {'id': 'ocorrencias', 'destino': 'ocorrencias', 'rotulo': 'Abrir Ocorrências',
     'chaves': [' ocorrencia', ' ocorrencias', ' disciplinar', ' indisciplina'],
     'texto': 'Docentes e secretaria registam ocorrências com gravidade, descrição e medida imediata; o DAP dá o parecer pedagógico e o Director da Escola homologa a medida disciplinar.'},
    {'id': 'antiia', 'destino': 'provas-anti-ia', 'rotulo': 'Abrir a Blindagem Anti-IA',
     'chaves': [' anti ia', ' prova codificada', ' prova protegida', ' proteger prova', ' proteger uma prova', ' prova contra ia', ' contra ia', ' blindagem', ' selos', ' embargo', ' qr da prova', ' escudo'],
     'texto': 'Na Blindagem Anti-IA escolha o Ano Lectivo e Buscar, carregue a prova (Word ou PDF), defina a identificação, a data de libertação (embargo) e, em "Selos e cópias", gere as cópias numeradas em PDF e/ou Word. '
              'O QR e o código de barras de cada cópia mostram "Prova sob embargo" até à data definida e registam cada leitura.'},
    {'id': 'folha_resposta', 'destino': 'folha-resposta', 'rotulo': 'Abrir a Folha de Resposta',
     'chaves': [' folha de resposta', ' grelha de respostas', ' folha personalizada'],
     'texto': 'Em Folha de Resposta Personalizada escolha o Ano Lectivo e Buscar, depois o âmbito (aluno, turma, classe ou em branco), a avaliação (tipo, disciplina, data, duração) e a grelha '
              '(perguntas, alternativas, cotação, versões, chave). Use "Pré-visualizar" e exporte em PDF ou Excel. '
              'O título da folha é «Folha de Respostas» e, fora do Exame Final, o trimestre escolhido; o tipo de avaliação e a disciplina estão nas caixas II e III. A folha leva o número de identificação (BI/DIRE/Passaporte) registado na ficha do aluno; sem registo, a linha fica em branco para preencher à mão. '
              'Na caixa «Classificação» há espaço de sobra acima de cada linha para escrever à mão os acertos, a nota e a assinatura. As folhas impressas antes desta alteração (grelha mais acima) continuam a ser lidas e corrigidas normalmente. '
              'No Exame Final o cabeçalho é o do Instituto Nacional de Exames, Certificação e Equivalências, assinam só o 1º e o 2º Vigilante (sem o nome do professor).'},
    {'id': 'cargos_guia', 'destino': 'minhas-atividades', 'rotulo': 'Abrir As Minhas Actividades',
     'chaves': [' director de turma', ' director de classe', ' delegado da disciplina', ' atividades do cargo', ' actividades do cargo', ' o que faz o delegado'],
     'texto': 'O Director Pedagógico nomeia os Directores de Classe e de Turma e os Delegados em Coordenadores de Classes, Turmas e Disciplinas, e atribui-lhes as actividades em "Cadastro de (DT, DC, Delegado) e suas Actividades" (sub-menu dos Coordenadores, com catálogo de sugestões, prazo e prioridade). '
              'O professor vê só as suas em "As Minhas Actividades de Cargo" e pode marcar Pendente, Em curso ou Concluída com uma nota. '
              'As páginas de Director de Turma, Director de Classe e As Minhas Actividades só aparecem no portal do professor a quem recebeu o cargo.'},
    {'id': 'crm_guia', 'destino': 'crm', 'rotulo': 'Abrir o CRM Escolar',
     'chaves': [' crm', ' registar contacto', ' registar um contacto', ' registo um contacto', ' contacto com o encarregado', ' atendimento ao encarregado'],
     'texto': 'No CRM Escolar (Direcção, DAP e Secretaria), "Alertas de evasão" lista alunos com muitas faltas efectivas ou propinas em atraso, filtrando por Classe e Turma; a Ficha mostra o encarregado, as faltas, as propinas e permite registar contactos. '
              '"Atendimentos" regista pedidos e reclamações com estado e prioridade até serem resolvidos.'},
    {'id': 'calendario_guia', 'destino': 'calendario', 'rotulo': 'Abrir o Calendário Escolar',
     'chaves': [' criar evento', ' importar calendario', ' carregar calendario', ' adicionar evento'],
     'texto': 'No Calendário Escolar a Direcção e o DAP configuram os eventos lectivos (testes, exames, conselhos, feriados), por formulário ou importando um ficheiro Excel/CSV com o modelo oficial, e podem arquivar o documento oficial do calendário. '
              'Todos os outros perfis consultam.'},
    {'id': 'regras_pedagogicas_guia', 'destino': 'regras-pedagogicas', 'rotulo': 'Abrir as Regras Pedagógicas',
     'chaves': [' regras pedagogicas', ' regra de aprovacao', ' regras de aprovacao', ' regra de transicao', ' regras de transicao', ' admissao ao exame', ' formacao de juri',
                ' formacao dos juris', ' formacao do juri', ' formar juri', ' formar os juris', ' juris por area', ' juri por area', ' base da formacao', ' definir regras'],
     'texto': 'Em Definições de Regras Pedagógicas (Área Pedagógica) a Direcção Pedagógica define, por ano lectivo: Aprovação (classes com exame), Transição (classes sem exame, com as disciplinas que influenciam a transição), '
              'Admissão ao exame e Formação de Júri por ciclo. Escolha o ano e Buscar, o tipo de regra e a classe (ou o ciclo). Enquanto uma regra não for definida aparece como "não definida". '
              'Os ciclos seguem o ESG: 1.º Ciclo = 7.ª a 9.ª classe e 2.º Ciclo = 10.ª a 12.ª; o sistema só mostra os ciclos das classes que a escola tem. '
              'A base de formação dos júris escolhe-se (Área/Secção, Turma ou Disciplina com todos os alunos da classe juntos), tanto na regra como ao formar os júris; no 1.º ciclo a base por omissão é a secção/área. '
              'As disciplinas decisivas escolhem-se com o botão "Seleccionar disciplinas" (janela com pesquisa); ao confirmar, ficam separadas por vírgula e guardam-se com a regra. '
              'A nota mínima de aprovação (e de transição) e o máximo de disciplinas negativas definidos aqui passam a valer nas pautas de exames, nos boletins, declarações, certificados e documentos Word, Excel e PDF: '
              'a nota positiva é a que, arredondada, atinge a nota mínima (com a mínima 10, 9,5 já é positiva e 9,4 é negativa), e as negativas aparecem a vermelho com esse limite. Enquanto a regra da classe não for definida, aplica-se o padrão do MEC (nota mínima 10 e nenhuma disciplina negativa). '
              'A formação automática de júris (Calendário e Júris dos Exames) mostra apenas as classes com exame e inclui só os alunos admitidos ao exame, segundo a regra de Admissão ao exame da escola.'},
    {'id': 'coordenadores_guia', 'destino': 'coordenadores-pedagogicos', 'rotulo': 'Abrir os Coordenadores',
     'chaves': [' nomear director', ' nomear um director', ' nomear delegado', ' nomear um delegado', ' coordenadores', ' nomeacao de director', ' nomeacao do director', ' nomear o director',
                ' nomeacao do director de turma', ' nomeacao do director de classe', ' nomear director de turma', ' nomear director de classe', ' nomear o delegado', ' nomear delegado de disciplina', ' nomear o delegado de disciplina', ' nomear um delegado de disciplina', ' quem nomeia'],
     'texto': 'Em Coordenadores de Classes, Turmas e Disciplinas (Área Pedagógica) o Director Pedagógico nomeia os Directores de Classe, os Directores de Turma e os Delegados de Disciplina, '
              'por filtros em cascata (Classe, Secção/Área, Turma). A nomeação aparece sozinha na classe e na turma e no painel do professor, sem preencher nada à mão.'},
    {'id': 'estatistica_por_ciclo_guia', 'destino': 'estatisticas-aproveitamento', 'rotulo': 'Abrir a Estatística do Aproveitamento',
     'chaves': [' mapa por ciclo', ' mapas por ciclo', ' mapa do 1o ciclo', ' mapa do 2o ciclo', ' mapa geral dos ciclos', ' estatistica por ciclo', ' mapa estatistico do ciclo', ' 03/03 por ciclo', ' ciclo 1 e 2'],
     'texto': 'Numa escola com os 2 Ciclos (1.º e 2.º Ciclos do Ensino Secundário) os mapas estatísticos têm um mapa para cada ciclo e o mapa geral que engloba os dois. '
              'Na Estatística do Aproveitamento Pedagógico (Direcção) aparece o selector «Mapa»: Geral (1.º + 2.º Ciclos), 1.º Ciclo ou 2.º Ciclo; o PDF e o Excel seguem o mapa escolhido e o título indica o ciclo. '
              'Na Estatística de Início do Ano (03/03) — Geral da Escola, escolha Todos (1.º Ciclo, 2.º Ciclo e Geral), só um ciclo ou o Geral; os mapas da turma e da classe pertencem sempre a um só ciclo. '
              'Escolas de um só ciclo não têm este selector.'},
    {'id': 'estatistica_pedagogica_guia', 'destino': 'estatistica-pedagogica', 'rotulo': 'Abrir a Estatística do Aproveitamento Pedagógico',
     'chaves': [' estatistica do aproveitamento pedagogico', ' aproveitamento pedagogico', ' mapa do director de classe', ' mapa do delegado', ' mapa da classe', ' estatistica pedagogica', ' meu aproveitamento pedagogico', ' aproveitamento pedagogico das minhas', ' mapa estatistico do delegado'],
     'texto': 'Em Estatística do Aproveitamento Pedagógico (Espaço do Docente) escolha o ano e Buscar: vê o aproveitamento de cada disciplina que lecciona, por trimestre e turma. '
              'Se foi nomeado Director de Classe tem o mapa da classe (feito com o aproveitamento de cada turma) e, se foi nomeado Delegado de Disciplina, o mapa de todos os professores da disciplina; ambos descarregam em PDF e Excel.'},
    {'id': 'codigo_utilizador_guia', 'destino': 'usuarios-senhas', 'rotulo': 'Abrir Utilizadores e Senhas',
     'chaves': [' formato do codigo', ' como e o codigo', ' codigo do utilizador', ' digito de controlo', ' luhn', ' codigo do professor', ' codigo do aluno', ' codigo do director'],
     'texto': 'Todos os utilizadores (alunos, professores e funcionários) têm o mesmo formato de código: código da escola, ponto e número de ordem de cadastramento, '
              'por exemplo 03029924.1. A ordem é contínua na escola e o código é permanente: não muda quando o aluno muda de classe ou turma. '
              'O aluno tem ainda um código longo, o que sai em todos os documentos: escola.ano do primeiro registo.sequencial.dígito de controlo (Luhn), por exemplo 03029924.2026.00006.D (D é o dígito); para entrar pode usar o curto ou o longo. A senha inicial do aluno é a sua data de nascimento (dd.mm.aaaa) e a do encarregado é o código de acesso; podem trocá-la quando quiserem. '
              'O Super Administrador vê o código e a senha inicial de todos os utilizadores de todas as escolas, e a Direcção vê a senha inicial das contas da Direcção (nas restantes vê como a pessoa entra), em Utilizadores & Permissões, enquanto a pessoa não mudar a senha; depois disso o Super Administrador continua a ver a senha actual que a pessoa escolheu (cópia cifrada, só dele e com consulta auditada; as escolhidas antes de 17 de Dezembro de 2026 não têm cópia) e, se ela a esquecer, repõe-se em Gerir Senha (Repor a senha inicial). No Cofre do Super Administrador só aparecem utilizadores depois de escolher a escola (ou de pesquisar por código, nome ou e-mail com 3 ou mais letras); a seguir escolhe o sector ou portal (Direcção, Sector Pedagógico, Secretaria, Finanças, Portal do Professor, Portal do Aluno, Portal do Encarregado) ou «Todos», e os botões PDF e Excel exportam essa selecção completa (documento confidencial, a exportação fica registada na auditoria). A Direcção imprime a Folha de acessos da turma (PDF) no Cofre, com o código de cada aluno: Classe, Secção / Área e Turma. '
              'Director de Turma, de Classe e Delegado de Disciplina não têm outro código: o professor entra com o seu e o cargo aparece-lhe automaticamente no painel do professor.'},
    {'id': 'areas_1_ciclo_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' areas da 9 classe', ' areas da 9a classe', ' ccs mcn ap', ' ccs mcn e ap', ' seccao da 9 classe', ' disciplinas por area', ' repetente por area', ' matricular na 9 classe', ' classe de exame do 1 ciclo'],
     'titulo': 'Matrícula na classe de exame do 1.º Ciclo (CCS, MCN, AP)',
     'texto': 'Matrícula na classe de exame do 1.º Ciclo (7.ª a 9.ª com exame). Em Alunos & Matrículas escolha a classe. '
              'Não repetente: não há Secção / Área a escolher; faz CCS, MCN e AP e todas as disciplinas entram automaticamente. '
              'Repetente: em «Repetente?» escolha «Sim» e marque a área (as disciplinas dela ficam marcadas) ou só algumas disciplinas. '
              'O Boletim de Matrícula sai com uma coluna por área e o recibo de matrícula com as disciplinas de cada uma. '
              'As classes do 2.º Ciclo continuam a escolher a Secção / Área.'},
    {'id': 'repetente_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' matricular um aluno repetente', ' inscrever um aluno repetente', ' aluno e repetente', ' marcar repetente', ' marcar como repetente', ' matricular repetente', ' matricular um repetente', ' inscrever repetente', ' campo repetente', ' disciplinas do repetente', ' repetente escolhe',
                ' disciplinas que reprovou', ' disciplinas reprovadas na matricula', ' disciplinas a frequentar', ' disciplinas que vai fazer', ' escolher disciplinas do aluno', ' repetir a classe'],
     'texto': 'Na matrícula (e em Editar aluno) o campo "Repetente?" é Não ou Sim. Com "Não", o aluno frequenta automaticamente todas as disciplinas da Classe e da Secção / Área escolhidas. '
              'Com "Sim", o sistema procura o ano lectivo anterior do mesmo aluno (pelo registo ou pelo número do documento de identificação) e marca sozinho as disciplinas em que reprovou, com a média e o ano; '
              'pode marcar ou desmarcar. Se não houver registo anterior, as disciplinas aparecem marcadas por nenhuma e escolhem-se à mão (é preciso escolher pelo menos uma). '
              'O aluno não aparece na caderneta, nas presenças nem nas pautas das disciplinas que não frequenta. A situação vale para o ano lectivo (e classe) em que foi registada. '
              'Atenção: as notas aprovadas em anos anteriores não passam para o novo ano; certificados e declarações de um repetente parcial devem ser conferidos pela Secretaria.'},
    {'id': 'documentos_identificacao_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' documentos de identificacao', ' documento de identificacao', ' carregar o bi', ' anexar o bi', ' anexar documentos', ' anexar documento', ' importar documentos', ' carregar documentos',
                ' documentos do aluno', ' documentos do professor', ' documentos do funcionario', ' documentos dos funcionarios', ' exportar identificacao', ' copia do bi'],
     'texto': 'Os documentos de identificação são opcionais e aceitam PDF, JPG ou PNG até 5 MB, no máximo 10 por pessoa. Alunos: no formulário de matrícula ou em Editar aluno, em "Documentos de identificação". '
              'Professores: na ficha do professor ou no botão de identificação da lista. Funcionários: no cadastro ou no botão de identificação da lista de Funcionários. '
              'Cada professor e funcionário carrega os seus em "Meu Perfil & Alterar Senha" > "Os meus documentos de identificação e fotografia". '
              'Os membros da Direcção registam-se em Definições da escola > Direcção da Escola, onde também há fotografia e documentos. '
              'A Secretaria e a Direcção vêem, descarregam e exportam em ZIP (um a um, ou todo o pessoal no botão "Identificação"). Alunos e encarregados não têm acesso.'},
    {'id': 'meus_documentos_guia', 'destino': 'professor-perfil', 'rotulo': 'Abrir o Meu Perfil',
     'chaves': [' documentos de identificacao', ' documento de identificacao', ' os meus documentos', ' meus documentos', ' carregar o meu bi', ' anexar o meu bi', ' o meu bi', ' minha fotografia', ' minha foto'],
     'texto': 'No Meu Perfil, o botão "Os meus documentos de identificação e fotografia" permite carregar os seus documentos (opcional; PDF, JPG ou PNG até 5 MB, no máximo 10), descarregá-los, apagá-los e exportá-los em ZIP, '
              'e ainda a fotografia meio corpo. A Secretaria e a Direcção da escola também os podem ver e exportar.'},
    {'id': 'foto_meio_corpo_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' foto meio corpo', ' fotografia meio corpo', ' foto recusada', ' foto rejeitada', ' foto foi recusada', ' foto foi rejeitada', ' recusa a foto', ' recusou a foto', ' fotografia recusada', ' fotografia rejeitada', ' nao aceita a foto', ' nao aceita a fotografia',
                ' corpo inteiro', ' foto do aluno', ' fotografia do aluno', ' carregar foto', ' carregar fotografia'],
     'texto': 'A fotografia é opcional e tem de ser de meio corpo, de frente, com o rosto bem visível. É verificada logo que a escolhe: fotografia de corpo inteiro (da cabeça aos pés), sem rosto visível ou que não seja uma imagem é recusada '
              'e apagada no momento, sem ficar guardada. Se uma fotografia correcta for recusada, aproxime o enquadramento (cabeça e tronco) e use boa luz.'},
    {'id': 'percurso_processo_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' ultima escola', ' escola anterior', ' escola de proveniencia', ' documentacao do processo individual', ' processo individual', ' documentos entregues', ' documentacao entregue'],
     'texto': 'Na matrícula (e em Editar aluno) registam-se a "Última escola frequentada" e o "Ano". Em "Documentação do Processo Individual entregue?" escolha "Sim" para aparecer a lista e assinalar o que foi entregue (BI, Passaporte, DIRE, Certidão de Nascimento, Boletim de Nascimento, Cédula Pessoal, Certificado da classe anterior) ou "Não". '
              'Estes dados saem no Boletim de Matrícula.'},
    {'id': 'area_aluno_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' sem area', ' area por definir', ' atribuir area', ' atribuir a area', ' atribuir a seccao', ' area a confirmar', ' confirmar area', ' aluno nao aparece na caderneta', ' historico do aluno', ' historico de turma', ' repor turma', ' repor area', ' repor anterior'],
     'texto': 'O sistema não adivinha a Secção / Área. Preenche-a só quando há uma única resposta (a turma tem área ou a classe tem uma só); nos outros casos o aluno fica "Área por definir" e só frequenta as disciplinas comuns, por isso não aparece nas cadernetas das disciplinas específicas. '
              'Em Alunos, o botão "Sem área" permite filtrar por Classe e Turma, seleccionar vários alunos e atribuir a área de uma vez; em "A confirmar" verifique as áreas que podem ter sido preenchidas pelo sistema antigo. '
              'Em Editar aluno, "Histórico de Classe, Área e Turma" mostra quem mudou o quê e permite "Repor anterior".'},
    {'id': 'editar_aluno_dados_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' editar aluno', ' editar o aluno', ' editar dados do aluno', ' editar os dados do aluno', ' area vazia', ' area desaparece', ' turma desaparece', ' mudar a area do aluno', ' mudar a seccao do aluno', ' campos vazios ao editar', ' editar turma', ' editar disciplina'],
     'texto': 'Em Editar aluno, a Classe, a Secção / Área e a Turma aparecem como estão gravadas e o sistema não as retira: só mudam se as alterar. '
              'Se mudar a Classe, escolha também a turma da nova classe (ou "Sem turma"); o sistema avisa antes de guardar. '
              'Nas outras janelas de edição (turma, disciplina, alocação, escola) os campos também abrem preenchidos. Guardar uma turma não apaga a área que cada aluno já tem.'},
    {'id': 'parentesco_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' parentesco', ' irmao encarregado', ' tio encarregado', ' sobrinho', ' avo encarregado', ' encarregado e o tio', ' encarregado e a avo', ' encarregado e o irmao'],
     'texto': 'Em "Encarregado de Educação é" escolha Pai, Mãe, Eu próprio, Irmão/Irmã, Tio/Tia, Sobrinho/Sobrinha, Avô/Avó ou Outro. Com Pai, Mãe e Eu próprio o nome preenche-se sozinho; nos restantes escreve-se. '
              'O parentesco sai no Boletim de Matrícula; com "Eu próprio" o campo sai trancado (----).'},
    {'id': 'camara_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' tirar foto', ' tirar a foto', ' tirar fotografia', ' tirar a fotografia', ' usar a camara', ' pela camara', ' camara nao abre', ' webcam'],
     'texto': 'A fotografia escolhe-se de uma de duas formas: "Importar foto" (um ficheiro) ou "Tirar foto", que abre a câmara do aparelho: enquadre cabeça e tronco e carregue em "Capturar" ("Trocar câmara" muda entre a da frente e a de trás). '
              'Se o navegador pedir autorização para a câmara, aceite; uma fotografia recusada não é guardada e pode tirar outra.'},
    {'id': 'camara_pessoal_guia', 'destino': 'professor-perfil', 'rotulo': 'Abrir o Meu Perfil',
     'chaves': [' tirar foto', ' tirar a foto', ' tirar fotografia', ' tirar a fotografia', ' usar a camara', ' pela camara', ' webcam'],
     'texto': 'No Meu Perfil, em "Os meus documentos de identificação e fotografia", a fotografia escolhe-se com "Importar foto" (um ficheiro) ou "Tirar foto" (câmara do aparelho), a meio corpo.'},
    {'id': 'encarregado_guia', 'destino': 'alunos', 'rotulo': 'Abrir Alunos & Matrículas',
     'chaves': [' codigo de acesso do aluno', ' codigo de acesso do encarregado', ' ver o codigo de acesso', ' codigo do encarregado', ' acesso do encarregado', ' encarregado de educacao acede', ' profissao do encarregado', ' encarregado e o pai', ' encarregado sou eu'],
     'texto': 'Ao matricular, o sistema gera o código do aluno e também o código do encarregado de educação (começa por EE), que dá acesso ao Portal do educando. '
              'Logo após o cadastro aparece a mensagem com o Código Oficial do Aluno, o Código de Acesso do Aluno e o Código de Acesso do Encarregado; ambos voltam a ver-se na ficha do aluno (Editar). '
              'Em "Encarregado de Educação é" escolha Pai, Mãe, Eu próprio ou Outro: Pai e Mãe preenchem o nome sozinhos, "Eu próprio" usa os dados do aluno e "Outro" preenche-se à mão. Regista-se também a profissão.'},    {'id': 'homologacao_guia', 'destino': 'homologacao', 'rotulo': 'Abrir a Homologação',
     'chaves': [' homologacao', ' homologar', ' o que falta homologar', ' por homologar', ' quem homologa', ' pendentes de homologacao', ' aguarda homologacao'],
     'texto': 'Só o Director da Escola homologa. Em Homologação (Sector Pedagógico, Secretaria e Finanças) aparece sozinho tudo o que está à espera: nomeações de Directores de Classe, de Turma e Delegados, horários, '
              'eventos propostos do calendário, transferências/anulações de matrícula, receitas/despesas, vencimentos e património. Ao entrar no sistema surge uma janela de aviso, e uma faixa no topo e o número no menu mantêm-se enquanto houver pendentes. Pode decidir um a um, os marcados ou todos de uma vez. '
              'Ao rejeitar pode escrever o motivo (obrigatório nas transferências): o sector que submeteu vê-o na resposta. '
              'No separador «Já decididos» fica guardado tudo o que já homologou, aprovou ou rejeitou, SEPARADO por sector (Pedagógico, Secretaria e Finanças): vê quantos e quais, com os filtros Sector, Tipo e Decisão.'},
    {'id': 'respostas_homologacao_guia', 'destino': 'respostas-homologacao', 'rotulo': 'Abrir as Respostas do Director',
     'chaves': [' respostas do director', ' resposta do director', ' o director homologou', ' o director aprovou', ' o director rejeitou', ' foi homologado', ' foi aprovado', ' foi rejeitado', ' ja homologou', ' ja aprovou'],
     'texto': 'Quando o Director da Escola homologa, aprova ou rejeita o que o seu sector submeteu (Sector Pedagógico, Secretaria ou Finanças), recebe a resposta de forma visível: uma janela ao entrar no sistema, uma faixa no topo de todas as páginas, '
              'o número no menu e no separador do navegador. Em «Respostas do Director (Homologação)» vê quantos e quais já foram homologados/aprovados ou rejeitados (com o motivo da rejeição), só os do seu sector, com os filtros Tipo e Decisão. '
              'Abrir a página marca as respostas como vistas e o aviso desaparece.'},    # ---- Painel do Super Admin (plataforma)
    {'id': 'saas_painel', 'destino': 'saas', 'rotulo': 'Abrir o Painel Master',
     'chaves': [' painel master', ' o que mostra o painel', ' metricas', ' churn', ' escolas vencidas'],
     'texto': 'O Painel Master SaaS (exclusivo do Super Admin) mostra em tempo real o MRR, o ARR, o churn, as escolas activas e vencidas e o total de alunos e professores na plataforma, '
              'e é a partir dele que se cadastram escolas, se inspeccionam e se renovam assinaturas.'},
    {'id': 'saas_cadastrar', 'destino': 'saas', 'rotulo': 'Abrir o Painel Master',
     'chaves': [' cadastrar escola', ' nova escola', ' criar escola', ' adicionar escola', ' registar escola', ' relatorio de cadastro',
                ' senhas da escola', ' codigos da escola', ' codigo de utilizador da escola', ' imprimir cadastro', ' senha do director'],
     'texto': 'No Painel Master escolha "Cadastrar Nova Escola" e preencha província, distrito, plano e data de adesão. O sistema gera o código institucional da escola '
              '(por exemplo 0808S0001) e cria automaticamente as contas directivas: Administrador, Director, DAP e Chefe da Secretaria. '
              'Indique também a categoria da escola (Ensino Primário; Ensino Básico / 1.º Ciclo do Ensino Secundário; 2.º Ciclo; ou 1.º e 2.º Ciclos) e se a instituição usa Classes ou Níveis: '
              'com Classes, o Super Admin autoriza por botões as classes que a escola pode cadastrar (só as da categoria); com Níveis não há classes. '
              'Na categoria 1.º e 2.º Ciclos podem existir até 2 Directores Pedagógicos (um por ciclo), cada um com as classes que coordena. Tudo isto só se define no painel do Super Admin. '
              'Ao terminar o cadastro abre-se o Relatório de Cadastro (PDF confidencial) com todos os dados da escola e o código de utilizador e a senha de cada conta da direcção; '
              'fica logo descarregado e tem o botão "Imprimir relatório". Depois, na lista de escolas, o botão da chave descarrega-o outra vez. '
              'Só as contas que ainda não mudaram a senha mostram a senha inicial (aleatória, formato XXXX-XXXX, na Direcção; telefone ou código nas de Secretaria e Financeiro); as senhas já mudadas estão cifradas e não se consultam: '
              'o Super Admin repõe-as em Gerir Senha. Cada emissão fica na auditoria. Entregue o relatório apenas à Direcção da escola. '
              'Não existe senha por omissão: se deixar a senha do Director em branco, o sistema gera uma senha forte e aleatória que aparece no relatório; '
              'se escrever uma, tem de ter pelo menos 8 caracteres e não pode ser previsível (como 123456).'},
    {'id': 'saas_categoria_classes', 'destino': 'saas', 'rotulo': 'Abrir o Painel Master',
     'chaves': [' categoria da escola', ' classes autorizadas', ' autorizar classes', ' usa niveis', ' escola de niveis', ' dois directores pedagogicos', ' director pedagogico do ciclo', ' 1o ciclo', ' 2o ciclo'],
     'texto': 'Em Editar Escola (Painel Master, só Super Admin) escolhe-se a categoria (Primário 1.ª–6.ª; Básico/1.º Ciclo 1.ª–9.ª (há escolas básicas que começam na 1.ª classe); 2.º Ciclo 10.ª–12.ª; 1.º e 2.º Ciclos 7.ª–12.ª), '
              'se a instituição usa Classes ou Níveis e quais classes ficam autorizadas. A escola não consegue cadastrar classes fora da autorização nem mudar o regime. '
              'Só não se retira uma classe que já tenha disciplinas, secções ou turmas. No 1.º e 2.º Ciclos pode haver 2 Directores Pedagógicos, cada um a coordenar as classes do seu ciclo.'},
    {'id': 'saas_inspeccionar', 'destino': 'saas', 'rotulo': 'Abrir o Painel Master',
     'chaves': [' inspecionar', ' inspeccionar', ' entrar na escola', ' abrir a escola', ' ver uma escola', ' inspecao'],
     'texto': 'Para ver uma escola por dentro, use o botão "Inspecionar" no Painel Master: abre o painel dessa escola sem pedir a senha local, e as suas acções ficam marcadas '
              'na auditoria como "SuperAdmin em inspecção". Para voltar à visão global, use "Voltar ao SaaS". Só com uma escola em inspecção posso responder sobre os dados dela.'},
    {'id': 'saas_renovar', 'destino': 'saas', 'rotulo': 'Abrir o Painel Master',
     'chaves': [' renovar assinatura', ' prolongar assinatura', ' renovar a assinatura', ' dias de vigencia', ' estender assinatura'],
     'texto': 'No Painel Master, "Renovar Assinatura" acrescenta dias de vigência ao contrato da escola escolhida e restaura o estado activo. '
              'O "Comprovativo de Contrato" descarrega em PDF a minuta com os termos do plano e os limites de utilização.'},
    {'id': 'pagamentos_saas', 'destino': 'pagamentos-saas', 'rotulo': 'Abrir Assinaturas & Pagamentos SaaS',
     'chaves': [' validar comprovativo', ' confirmar pagamento', ' rejeitar pagamento', ' pagamentos das escolas', ' faturas das escolas', ' comprovativo da escola'],
     'texto': 'Em Assinaturas & Pagamentos SaaS o Super Admin acompanha as faturas das escolas e valida os comprovativos de pagamento enviados por elas (M-Pesa, e-Mola ou transferência): '
              'cada pagamento fica "enviado" até ser confirmado ou rejeitado (a rejeição leva um motivo). '
              'O relatório com os totais (pago, pendente e em atraso) descarrega-se em PDF ou em Excel; o Super Admin pode exportar em Excel '
              'em todos os seus painéis, sem precisar de escolher uma escola. Aluno e Encarregado só exportam em PDF.'},
    {'id': 'acessos_guia', 'destino': 'acessos', 'rotulo': 'Abrir os Acessos',
     'chaves': [' registo de acessos', ' tentativas invalidas', ' sessoes iniciadas', ' log de acessos', ' acessos das escolas'],
     'texto': 'Em Acessos vê o registo cronológico das sessões iniciadas, das tentativas inválidas de autenticação e dos bloqueios por assinatura expirada, com data, hora e dispositivo.'},
    {'id': 'pedir_documentos', 'destino': 'aluno-perfil', 'rotulo': 'Abrir O Meu Perfil',
     'chaves': [' pedir declaracao', ' preciso de uma declaracao', ' preciso de declaracao', ' pedir certificado', ' preciso de um certificado', ' pedir boletim', ' quero o boletim',
                ' declaracao com notas', ' segunda via'],
     'texto': 'Declarações, certificados e boletins são emitidos pela secretaria da escola: dirija-se à secretaria (ou peça por escrito) indicando o documento de que precisa. '
              'No Espaço do Aluno pode consultar o seu perfil e as notas publicadas; os documentos oficiais levam código e QR de verificação.'},
    {'id': 'recuperar_acesso', 'destino': None,
     'chaves': [' esqueci a senha', ' esqueci a palavra', ' perdi a senha', ' nao consigo entrar', ' nao consigo aceder', ' recuperar acesso', ' trocar a senha', ' alterar a senha',
                ' mudar a senha', ' conta bloqueada', ' primeiro acesso', ' senha inicial', ' defina a sua palavra-passe', ' senha igual a inicial', ' obrigado a trocar'],
     'texto': 'Se não consegue entrar, use "Esqueci a senha" no ecrã de login. Se continuar sem acesso, peça a redefinição da palavra-passe à Direcção ou à Secretaria da escola, '
              'que gerem as contas. Pode alterar a sua própria senha em "Meu Perfil & Alterar Senha", no fundo do menu. '
              'No primeiro acesso, a Direcção da escola entra com uma senha inicial aleatória no formato XXXX-XXXX (maiúsculas ou minúsculas valem o mesmo, o hífen é opcional), que o Super Admin e a Direcção consultam no Cofre. Os restantes utilizadores entram com a data de nascimento (aluno), o telefone ou o código de acesso. '
              'Para o aluno, o encarregado e o docente dos planos de aula a troca é facultativa. Ao pessoal da escola, '
              'ao entrar com a senha inicial abre-se a janela "Defina a sua palavra-passe", que não se pode fechar: escreva a senha inicial como senha actual e escolha uma nova com pelo menos 8 caracteres, '
              'diferente da inicial. Só depois o sistema abre.'},
    {'id': 'sair_sistema', 'destino': None,
     'chaves': [' sair do sistema', ' terminar sessao', ' terminar a sessao', ' botao sair', ' logout'],
     'texto': 'Para sair, clique em "Sair do Sistema", no canto superior direito do ecrã (no telemóvel aparece só o ícone). '
              'A mesma opção existe como "Terminar Sessão" no menu do seu nome.'},
    {'id': 'menu_destaque', 'destino': None,
     'chaves': [' destaque do menu', ' animacao do menu', ' cor do menu', ' menu muda de cor', ' pagina atual do menu', ' em que pagina estou', ' ponto luminoso'],
     'texto': 'No menu lateral, a página para onde aponta acende com a cor da sua família e mostra a seta «›» (Entrar); ao clicar, uma onda de luz e uma barra de progresso confirmam a entrada. '
              'A página onde está fica marcada com uma barra branca e um ponto luminoso. Com o teclado (Tab) o efeito é o mesmo; em telemóvel aparece a onda ao tocar. '
              'Se o aparelho tiver "reduzir movimento" activado, só a cor muda.'},
    {'id': 'ia_assistente', 'destino': 'assistente-relatorio', 'rotulo': 'Abrir o Relatório do Assistente',
     'chaves': [' inteligencia artificial', ' claude', ' gemini', ' ligar a ia', ' ligo a ia', ' escolher a ia', ' escolho a ia', ' desligar a ia'],
     'texto': 'Em Relatório do Assistente, o Super Administrador escolhe a IA que usa (Claude Haiku, Gemini ou nenhuma) e quais ficam disponíveis aos utilizadores. '
              'A IA só responde às perguntas que o assistente não percebe, até 30 por dia em todo o sistema. Com duas disponíveis, cada utilizador escolhe no ecrã do Assistente. '
              'O Super Administrador vê também o estado de cada IA no topo do ecrã do Assistente Virtual, com o botão Escolher a IA. As chaves são postas no servidor, nunca no sistema.'},
    {'id': 'material_portais_guia', 'destino': 'material-portais', 'rotulo': 'Abrir Manuais & Documentação',
     'chaves': [' manuais e documentacao', ' manual do sistema', ' manual do utilizador', ' documentacao do sistema', ' cartaz', ' cartazes', ' roteiro', ' material de formacao'],
     'texto': 'Em Manuais & Documentação, o Super Administrador descarrega o roteiro rápido e o cartaz de cada portal e a documentação completa do sistema em PDF e Word. '
              'Só o Super Administrador tem acesso: é ele que os entrega e explica aos utilizadores. A documentação completa é reservada e deve ser revista antes de ser entregue.'},
    {'id': 'assistente_guia', 'destino': 'assistente', 'rotulo': 'Abrir o Assistente',
     'chaves': [' o que sabes', ' o que podes', ' ajuda ', ' como funcionas', ' para que serves'],
     'texto': 'Sou o assistente do SIGEIMA. Respondo (só em leitura) com dados reais da escola e com os guias dos módulos. Pergunte, por exemplo, por faltas, notas, propinas, horário, calendário, exames, transferências, '
              'ou "como lanço as notas?". Conheço as páginas do seu painel: pergunte "que páginas tem este painel?", "o que faz esta página?", "que campos tem…?" ou "onde está o botão…?". '
              'Para dados de um aluno, escolha-o primeiro. Se eu não souber, diga-me que a resposta não ajudou.'},
]

# "Onde fica X?" — id do ecrã → (rótulo, palavras-chave normalizadas)
NAVEGACAO = {
    'dashboard': ('o Painel', [' painel', ' dashboard', ' inicio']),
    'sintese': ('o Dashboard', [' sintese', ' resumo do portal']),
    'alunos': ('Alunos & Matrículas', [' alunos', ' matriculas']),
    'inscricoes-online': ('as Inscrições Online', [' inscricoes online', ' pedidos de inscricao']),
    'turmas': ('Turmas', [' turmas']),
    'horarios': ('Horários', [' horario', ' horarios']),
    'professores': ('Atribuição & Docentes', [' professores', ' docentes']),
    'plano-curricular': ('o Plano Curricular', [' plano curricular', ' disciplinas']),
    'caderneta': ('a Caderneta', [' caderneta', ' lancar notas']),
    'pautas': ('Pautas & Actas', [' pautas', ' pauta', ' actas']),
    'exames': ('Exames', [' exames', ' exame']),
    'termos-exame': ('os Termos de Exame', [' termo de exame', ' termos de exame', ' livro de termos']),
    'calendario-exames': ('o Calendário e Júris dos Exames', [' juris', ' calendario de exames', ' calendario dos exames']),
    'calendario': ('o Calendário Escolar', [' calendario']),
    'presencas': ('Presenças dos Alunos', [' presencas', ' faltas']),
    'transferencias': ('Transferências & Anulações', [' transferencias', ' transferencia']),
    'certificados': ('Certificados & Declarações', [' certificados', ' declaracoes', ' declaracao']),
    'impressao': ('a Central de Impressão', [' impressao', ' imprimir', ' boletim']),
    'pagamentos': ('Propinas & Mensalidades', [' propinas', ' mensalidades', ' pagamentos']),
    'despesas': ('Receitas & Despesas', [' despesas', ' receitas']),
    'comunicados': ('Comunicados', [' comunicados', ' circulares']),
    'ocorrencias': ('Ocorrências Disciplinares', [' ocorrencias', ' disciplina']),
    'sumarios': ('Planos de Aula & Sumários', [' sumarios', ' planos de aula']),
    'planos-de-aula': ('Planos de Aula (Word e PDF)', [' plano de aula word', ' plano de aula pdf']),
    'percurso': ('Percurso & Matrícula por Ano', [' percurso', ' renovar matricula']),
    'plano-alunos': ('Plano de Alunos e Turmas', [' plano de alunos', ' previsao de alunos']),
    'material-escolar': ('o Material Escolar', [' material escolar', ' manuais']),
    'estatisticas-aproveitamento': ('a Estatística de Aproveitamento', [' estatistica', ' estatisticas']),
    'atribuicoes-cargos': ('Cadastro de (DT, DC, Delegado) e suas Actividades', [' actividades dos cargos', ' atividades dos cargos', ' cadastro de dt', ' suas actividades']),
    'minhas-atividades': ('As Minhas Actividades de Cargo', [' minhas atividades', ' minhas actividades']),
    'homologacao': ('a Homologação (Sector Pedagógico e Secretaria)', [' homologacao', ' por homologar']),
    'respostas-homologacao': ('as Respostas do Director (Homologação)', [' respostas do director', ' resposta do director']),
    'regras-pedagogicas': ('as Definições de Regras Pedagógicas', [' regras pedagogicas', ' regras de aprovacao', ' regras de transicao']),
    'coordenadores-pedagogicos': ('os Coordenadores de Classes, Turmas e Disciplinas', [' coordenadores', ' delegados de disciplina']),
    'estatistica-pedagogica': ('a Estatística do Aproveitamento Pedagógico', [' aproveitamento pedagogico']),
    'provas-anti-ia': ('a Blindagem Anti-IA', [' anti ia', ' provas']),
    'folha-resposta': ('a Folha de Resposta', [' folha de resposta']),
    'usuarios-senhas': ('Utilizadores & Permissões', [' utilizadores', ' senhas', ' permissoes']),
    'funcionarios-secretaria': ('os Funcionários da Secretaria', [' funcionarios da secretaria', ' chefe da secretaria']),
    'categorias-deficiencias': ('as Categorias e Deficiências', [' categorias e deficiencias', ' tipos de deficiencia']),
    'cadastro-professores': ('o Cadastro de Todos os Professores', [' cadastro de professores', ' ficha do professor']),
    'guias-marcha': ('as Guias de Marcha', [' guia de marcha', ' guias de marcha']),
    'prontidao': ('o Estado de Configuração', [' estado de configuracao', ' prontidao']),
    'auditoria': ('a Auditoria', [' auditoria']),
    'assinatura-escola': ('a Assinatura do Sistema', [' assinatura', ' subscricao']),
    'prompt-gateway': ('o Gateway SMS', [' gateway', ' sms']),
    'crm': ('o CRM Escolar', [' crm', ' encarregados']),
    'aluno-perfil': ('O Meu Perfil', [' meu perfil']),
    'aluno-notas': ('As Minhas Notas', [' minhas notas', ' notas']),
    'aluno-faltas': ('As Minhas Faltas', [' minhas faltas']),
    'aluno-pagamentos': ('As Minhas Propinas', [' minhas propinas']),
    'aluno-calendario': ('o Calendário Académico', [' calendario academico']),
    'assistente': ('o Assistente', [' assistente']),
    'saas': ('o Painel Master', [' painel master', ' escolas', ' mrr']),
    'gestor-planos': ('o Gestor de plano SaaS', [' gestor de planos', ' gestor de plano']),
    'pagamentos-saas': ('Assinaturas & Pagamentos SaaS', [' pagamentos saas', ' comprovativos', ' faturas']),
    'acessos': ('os Acessos', [' acessos', ' sessoes']),
    'material-portais': ('os Manuais & Documentação', [' manuais e documentacao', ' cartazes', ' roteiros']),
    'assistente-relatorio': ('o Relatório do Assistente', [' relatorio do assistente', ' relatorio']),
    'professor-perfil': ('o Meu Perfil Docente', [' perfil docente']),
}
