"""
Guias do Assistente sobre segurança e cópias de segurança (só para o Super Admin: o destino é o painel SaaS).
Texto fiel a docs/BACKUP_GOOGLE_DRIVE.md e docs/AUDITORIA_SEGURANCA_2026-12.md. Quando esses documentos mudarem, actualizar aqui.

Mesmo formato de guias.GUIAS; são acrescentados ao registo em capacidades.py.
"""

GUIAS_SEGURANCA = [
    {'id': 'backup_gdrive_guia', 'destino': 'saas', 'rotulo': 'Abrir o painel do Super Admin',
     'chaves': [' backup', ' backups', ' backup para o google drive', ' backup no google drive', ' backups no google drive', ' backup do sistema', ' copia de seguranca', ' copias de seguranca', ' google drive', ' drive do google', ' backup horario',
                ' backup de hora em hora', ' restaurar backup', ' restauro', ' chave de cifra', ' chave de recuperacao', ' perdi a vm', ' perdi o servidor'],
     'texto': 'De 60 em 60 minutos (ao minuto 15) o sistema copia TODOS os dados reais para o Google Drive, já cifrados: a base de dados completa, os ficheiros gravados '
              '(provas físicas, anexos e comprovativos) e a configuração do servidor. Ficam cópias de cada hora (48 horas), de cada dia (30 dias) e de cada semana (90 dias); '
              'o que for alterado ou apagado nos ficheiros fica guardado 30 dias. Há ainda a cópia para o Supabase, de 6 em 6 horas. O custo é zero e o limite de 6 dólares por mês mantém-se. '
              'Configuração única, feita pelo dono: no Windows, correr scripts\\configurar-backup-gdrive.ps1, abrir no navegador o endereço que aparece, entrar na conta Google e aceitar só o acesso aos ficheiros da aplicação. '
              'No fim aparece UMA vez a chave de recuperação: guarde-a fora do servidor, porque sem ela os backups não abrem. '
              'Para ver o estado, no servidor: bash scripts/backup-gdrive.sh --estado (avisa se falhou ou se tem mais de 130 minutos). '
              'Todos os meses deve correr o ensaio de restauro, bash scripts/restaurar-backup-gdrive.sh ensaio, que prova que o backup abre sem tocar nos dados reais. '
              'Se perder o servidor: crie outro, recupere o código do GitHub, recrie os acessos ao Drive com a chave guardada e descarregue a última base de dados e os ficheiros (docs/BACKUP_GOOGLE_DRIVE.md, secção 5). '
              'O backup nunca copia dados fictícios: só o que existe na base real.'},
    {'id': 'auditoria_seguranca_guia', 'destino': 'saas', 'rotulo': 'Abrir o painel do Super Admin',
     'chaves': [' auditoria de seguranca', ' seguranca do sistema', ' vulnerabilidades', ' vulnerabilidade', ' falhas de seguranca', ' melhorias de seguranca', ' pen test', ' risco de seguranca'],
     'texto': 'A auditoria de segurança de dezembro de 2026 está em docs/AUDITORIA_SEGURANCA_2026-12.md, com cada risco, a sua gravidade e o estado da correcção. '
              'Já foram corrigidos: as bibliotecas com vulnerabilidades (Django 5.2, DRF, SimpleJWT, Pillow), o pedido a endereços internos pelo gateway de SMS, o segredo público do webhook, as palavras-passe por omissão do servidor e o token na URL. '
              'A palavra-passe inicial das contas da Direcção (Administrador, Director, DAP e Chefe da Secretaria) passou a ser aleatória (formato XXXX-XXXX) e o Super Admin e a Direcção consultam-na no Cofre; os restantes utilizadores entram com a data de nascimento (aluno), o telefone ou o código e podem trocá-la quando quiserem. A troca no primeiro acesso é obrigatória só para o pessoal da escola (com EXIGIR_TROCA_PRIMEIRO_ACESSO ligado); para o aluno, o encarregado e o docente dos planos de aula é facultativa. '
              'As contas da Direcção criadas antes desta regra convertem-se no servidor (python manage.py gerar_senhas_iniciais_aleatorias, primeiro em ensaio e depois com --aplicar). '
              'O sistema já tem HTTPS com HSTS, bloqueio de início de sessão, segundo factor (TOTP), limites de pedidos, isolamento por escola, Swagger desligado em produção e o servidor com SSH só por chave, firewall e fail2ban. '
              'Ficam por fazer: tornar o segundo factor obrigatório para o Super Admin, Administrador e Director, correr o contentor sem privilégios de administrador, '
              'endurecer a política de conteúdo do navegador (CSP) e rever o bloqueio de conta que pode ser usado para impedir a entrada de outra pessoa.'},
]
