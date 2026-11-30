"""Cria a configuração da nova instalação, sem copiar segredos ou dados externos."""
from pathlib import Path
import os
import re
import secrets


def configurar(pasta=None):
    pasta = Path(pasta) if pasta else Path(__file__).resolve().parent
    modelo = (pasta / '.env.exemplo').read_text(encoding='utf-8')
    for chave in ('PAINEL_PASS', 'SESSION_SECRET', 'VERIFY_TOKEN'):
        modelo = re.sub(r'(?m)^'+chave+r'=.*$', chave+'='+secrets.token_urlsafe(32), modelo)
    try:
        fd = os.open(pasta / '.env', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit('O arquivo .env já existe; edite-o sem sobrescrever sua configuração.')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(modelo)
    (pasta / 'dados').mkdir(exist_ok=True)
    print('Arquivo .env criado com novos segredos locais. Nenhuma senha foi exibida.')
    print('Abra o .env e configure sua empresa, PostgreSQL, WhatsApp e domínio antes de iniciar.')
    print('A senha inicial do painel está no campo PAINEL_PASS desse arquivo.')


if __name__ == '__main__':
    configurar()
