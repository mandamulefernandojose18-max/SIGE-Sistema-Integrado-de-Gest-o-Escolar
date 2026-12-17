# Backup horário para o Google Drive

> Estado: scripts entregues; **só começam a copiar depois de o dono do sistema autorizar o Google Drive uma vez** (secção 2).
> Custo: **US$ 0** (15 GB gratuitos da conta Google; o rclone é gratuito) — dentro do guardrail de US$ 6/mês.

## 1. O que é copiado, e com que frequência

| O quê | Onde fica no Drive (cifrado) | Frequência | Retenção |
|---|---|---|---|
| Base de dados completa (`pg_dump` do esquema `public`: escolas, alunos, notas, pagamentos, utilizadores, auditoria…) | `base-de-dados/horario/` | **de 60 em 60 min** (minuto 15) | 48 horas |
| A primeira cópia de cada dia | `base-de-dados/diario/` | diária | 30 dias |
| A primeira cópia de cada semana | `base-de-dados/semanal/` | semanal | 90 dias |
| Ficheiros gravados (`backend/media`: provas físicas, anexos, comprovativos) | `media/atual/` (espelho) | de 60 em 60 min, só o que mudou | espelho |
| O que foi alterado/apagado em `media` | `media/versoes/<hora>/` | automático | 30 dias |
| `.env`, token DuckDNS, crontab | `configuracao/` | diária | 30 dias |

Estimativa de espaço (hoje: base ≈ 44 MB, media ≈ 246 MB): ≈ 4 GB dos 15 GB. O estado mostra o espaço livre do Drive; se descer de ~2 GB, reduzir `GDRIVE_RET_HORARIO` (por omissão `48h`).

O código-fonte não vai para o Drive (está no GitHub). O Supabase continua a receber a sua cópia de 6 em 6 h (`backup-supabase.sh`) — são **duas** réplicas fora da VM, em fornecedores diferentes.

## 2. Configuração única (≈ 5 minutos, feita pelo dono)

Pré-requisito: o código já estar na VM (`git push` + deploy). O deploy instala o cron; **antes da configuração, o cron limita-se a registar `NAO-CONFIGURADO`**.

No Windows, num terminal **seu** (a chave de cifra aparece no ecrã):

```powershell
.\scripts\configurar-backup-gdrive.ps1
```

O que acontece:

1. Abre-se uma sessão SSH com um túnel (porta 53682) para a VM.
2. A VM instala o `rclone` (se faltar) e mostra um endereço `http://localhost:53682/auth?...`. **Abra-o no navegador do seu computador**, entre na conta Google que vai guardar os backups e aceite.
   - O ecrã de consentimento deve pedir **apenas** acesso aos «ficheiros que utiliza com esta aplicação» (`drive.file`). Se pedir acesso a **todo** o Drive, **cancele**.
   - O token tem este âmbito mínimo: mesmo que a VM seja comprometida, o atacante **não** consegue ler o resto do seu Drive.
3. É gerada a **chave de cifra** (AES-256, nomes e conteúdo) e mostrada **uma única vez**. **Guarde-a fora da VM** (gestor de palavras-passe e/ou papel). Escreva `GUARDEI` para continuar.
4. O script testa o Drive e a cifra, instala o cron e faz o primeiro backup.

> ⚠️ **Sem a chave de cifra os backups não abrem — nem para si, nem para a Google.** Se perder a VM *e* a chave, perde os backups. A chave está também em `/root/.config/rclone/rclone.conf` na VM (permissões 600), mas não conte só com isso.

Para renovar a autorização (por exemplo, se revogar o acesso na conta Google): `.\scripts\configurar-backup-gdrive.ps1 -Reautorizar` (mantém a chave de cifra).

### Porque não uma conta de serviço / chave própria?
Uma conta de serviço não tem quota de armazenamento num Drive pessoal (erro `storageQuotaExceeded`). E um cliente OAuth próprio em modo «Testing» faz os tokens **expirarem de 7 em 7 dias** — o backup pararia sozinho. Por isso usa-se o cliente OAuth do rclone, que não expira com o uso.

## 3. Verificar que está a funcionar

Na VM (ou `ssh … "bash /var/www/sige/scripts/backup-gdrive.sh --estado"`):

```bash
bash scripts/backup-gdrive.sh --estado   # último resultado; sai com erro se falhou ou tem mais de 130 min
bash scripts/backup-gdrive.sh --testar   # confirma ligação ao Drive e que os nomes estão cifrados
tail -n 50 /var/backups/sige/gdrive.log  # registo
```

O deploy também mostra o estado no fim (`[AVISO]` se estiver por configurar ou atrasado).

## 4. Ensaio de restauro (fazer todos os meses)

Um backup que nunca foi restaurado não é um backup. O ensaio restaura a última cópia horária numa **base temporária**, compara contagens com a produção e apaga-a (não toca nos dados reais):

```bash
bash scripts/restaurar-backup-gdrive.sh listar
bash scripts/restaurar-backup-gdrive.sh ensaio
```

## 5. Restauro real (desastre)

Feito **de propósito, por uma pessoa**, nunca automático.

**A VM existe mas a base está corrompida/apagada**
1. `bash scripts/restaurar-backup-gdrive.sh listar` e escolher o ficheiro.
2. `bash scripts/restaurar-backup-gdrive.sh obter horario/sige_AAAAMMDD_HHMMSS.dump` → fica em `/var/backups/sige/restauro/`.
3. Parar a API (`docker compose stop backend`), restaurar com `restaurar_dump` / `pg_restore --clean --if-exists --no-owner -d <base>` (ver `scripts/migrar-supabase-para-vultr.sh` como modelo), arrancar a API e confirmar `/health/`.

**A VM foi perdida** (pior caso)
1. Criar a VM nova e recuperar o código (`git clone`) — ver `docs/GUIA_DE_IMPLANTACAO_E_DEVOPS.md`.
2. Instalar o rclone e recriar os dois remotos **com a chave de cifra guardada**: `rclone config` → remoto `gdrive` (tipo drive, scope `drive.file`, autorizar) e remoto `sigecrypt` (tipo crypt, `remote = gdrive:SIGE-Backups`, nomes `standard`, as **duas** palavras-passe guardadas).
3. Descarregar `configuracao/sige_config_<dia>.tar.gz` (contém `.env`, `duckdns/`, crontab), a última base e `media/atual/`, restaurar e subir os contentores.

## 6. Garantias e limites

- **Cifrado antes de sair da VM** (rclone `crypt`, AES-256 com nomes de ficheiros e pastas cifrados). O `--testar` falha se os nomes aparecerem em claro.
- **Verificado em cada hora**: o dump tem de ter tabelas com dados, e o tamanho no Drive tem de coincidir com o local; caso contrário o estado fica `FALHOU` e a cópia anterior mantém-se.
- **Protegido contra apagões**: o espelho de `media` guarda 30 dias de versões; a base tem cópias horária/diária/semanal.
- **Sem dados fictícios**: copia-se exclusivamente o que existe na base real.
- **Limite honesto**: o RPO é de **até 60 minutos** (o que se gravou depois do último minuto 15 só estaria na VM). Para menos, seria preciso replicação contínua (WAL), que não cabe na VM de 1 GB de RAM/orçamento actuais.
- A VM tem ~1 GB de RAM: o rclone usa blocos de 8 MB e 2 transferências paralelas. O backup não corre ao mesmo tempo que o do Supabase (minuto 40 das horas 0/6/12/18).
- Se o Drive ficar sem espaço, o envio falha e o estado mostra `FALHOU` — o deploy avisa.

## 7. Ficheiros

| Ficheiro | Papel |
|---|---|
| `scripts/backup-gdrive.sh` | o backup (cron), `--testar`, `--estado` |
| `scripts/configurar-backup-gdrive.sh` | configuração única na VM (autorização, cifra, cron, 1.º backup) |
| `scripts/configurar-backup-gdrive.ps1` | lançador no Windows (túnel SSH) |
| `scripts/restaurar-backup-gdrive.sh` | `listar`, `obter`, `ensaio` |
| `scripts/deploy-separated.sh` | instala o cron `15 * * * *` e mostra o estado |
| `/var/backups/sige/ULTIMO_BACKUP_GDRIVE[_OK]`, `gdrive.log` | estado e registo (na VM) |
