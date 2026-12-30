"""Cria a chave de envio (upload key) da aplicação Android. Executar uma única vez, pelo dono da conta.

    backend\\venv\\Scripts\\python.exe android\\criar_chave.py

A palavra-passe é escrita no ecrã por quem executa e não é guardada em lado nenhum. Os ficheiros ficam em
%USERPROFILE%\\sigeima-android-chave, fora do repositório. Guarde uma cópia de segurança dessa pasta.
Não precisa de Java: o formato PKCS12 é lido pelas ferramentas Android.
"""
import base64
import datetime
import getpass
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

ALIAS = 'sigeima-upload'
DESTINO = Path.home() / 'sigeima-android-chave'
REPOSITORIO = Path(__file__).resolve().parent.parent
MINIMO = 12


def criar(senha, destino=DESTINO):
    """Grava a chave em `destino` e devolve a impressão digital SHA-256. Nunca substitui uma chave."""
    destino = Path(destino).resolve()
    if destino == REPOSITORIO or REPOSITORIO in destino.parents:
        raise ValueError('A chave não pode ficar dentro do repositório.')
    if len(senha) < MINIMO:
        raise ValueError(f'A palavra-passe precisa de pelo menos {MINIMO} caracteres.')
    ficheiro = destino / f'{ALIAS}.p12'
    if ficheiro.exists():
        raise FileExistsError(f'Já existe uma chave em {ficheiro}. Não foi substituída.')

    chave = rsa.generate_private_key(public_exponent=65537, key_size=4096)
    nome = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, 'SIGEIMA'),
        x509.NameAttribute(NameOID.COUNTRY_NAME, 'MZ'),
    ])
    agora = datetime.datetime.now(datetime.timezone.utc)
    certificado = (
        x509.CertificateBuilder()
        .subject_name(nome)
        .issuer_name(nome)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora)
        # A Google Play exige validade para além de 2033
        .not_valid_after(agora + datetime.timedelta(days=365 * 30))
        .sign(chave, hashes.SHA256())
    )
    conteudo = pkcs12.serialize_key_and_certificates(
        ALIAS.encode(), chave, certificado, None,
        serialization.BestAvailableEncryption(senha.encode()),
    )
    destino.mkdir(parents=True, exist_ok=True)
    ficheiro.write_bytes(conteudo)
    (destino / f'{ALIAS}.p12.base64.txt').write_text(base64.b64encode(conteudo).decode(), encoding='ascii')
    return certificado.fingerprint(hashes.SHA256()).hex(':').upper()


def main():
    print(f'A chave será gravada em: {DESTINO}')
    senha = getpass.getpass(f'Escolha uma palavra-passe (mínimo {MINIMO} caracteres, sem acentos): ')
    if senha != getpass.getpass('Repita a palavra-passe: '):
        sys.exit('As palavras-passe não coincidem. Nada foi gravado.')
    if not senha.isascii():
        sys.exit('Use apenas letras sem acentos, números e símbolos comuns. Nada foi gravado.')
    try:
        impressao = criar(senha)
    except (ValueError, FileExistsError) as erro:
        sys.exit(str(erro))
    print('\nChave criada.')
    print(f'Impressão digital SHA-256: {impressao}')
    print('\nNo GitHub (Settings > Secrets and variables > Actions) crie dois segredos:')
    print(f'  ANDROID_KEYSTORE_BASE64    conteúdo de {DESTINO / (ALIAS + ".p12.base64.txt")}')
    print('  ANDROID_KEYSTORE_PASSWORD  a palavra-passe que acabou de escolher')
    print('\nGuarde uma cópia de segurança da pasta e da palavra-passe.')


if __name__ == '__main__':
    main()
