#!/usr/bin/env python3
"""
Gera o segredo da autenticação em dois fatores (2FA / TOTP) do painel da Ashley.

Uso:
    python3 gerar_totp.py [nome-da-empresa]

Rode este script UMA VEZ por cliente, na VPS. Ele:
  1. Gera um segredo aleatório (não é salvo em lugar nenhum além da tela);
  2. Mostra o link para escanear com Google Authenticator, Authy ou 1Password;
  3. Mostra o mesmo segredo em texto, para digitar manualmente se preferir.

Depois:
  - Cole o segredo em TOTP_SECRET= no .env do cliente (ex.: /opt/clientes/aeterna/.env)
  - systemctl restart ashley@<cliente>
  - No próximo login, o painel vai pedir o código de 6 dígitos do app.

Sem TOTP_SECRET no .env, o 2FA fica desligado — nenhum cliente é obrigado
a usar, mas é fortemente recomendado para todos.
"""
import base64
import secrets
import sys
import urllib.parse

def gerar_segredo() -> str:
    """32 caracteres em Base32 — o padrão aceito por todo app autenticador."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")

def main():
    empresa = sys.argv[1] if len(sys.argv) > 1 else "Ashley"
    segredo = gerar_segredo()

    uri = "otpauth://totp/{label}?secret={s}&issuer={i}&algorithm=SHA1&digits=6&period=30".format(
        label=urllib.parse.quote(f"{empresa} (painel)"),
        s=segredo,
        i=urllib.parse.quote("Aeterna IT Systems"),
    )

    print("=" * 64)
    print(" SEGREDO DO 2FA — GUARDE COM CUIDADO, NÃO ENVIE POR CHAT")
    print("=" * 64)
    print()
    print(f"  Empresa .......... {empresa}")
    print(f"  Segredo (Base32) . {segredo}")
    print()
    print("  1) Abra o Google Authenticator, Authy ou 1Password")
    print("  2) Escolha 'Inserir chave de configuração' / 'Enter setup key'")
    print(f"     Chave: {segredo}")
    print("     Tipo de tempo (Time based)")
    print()
    print("  Ou, se preferir escanear um QR code, gere um a partir deste link")
    print("  num leitor de QR de sua confiança (não cole em site desconhecido):")
    print()
    print(f"  {uri}")
    print()
    print("-" * 64)
    print(" PRÓXIMO PASSO")
    print("-" * 64)
    print(f"  echo 'TOTP_SECRET={segredo}' >> /opt/clientes/<slug>/.env")
    print("  systemctl restart ashley@<slug>")
    print()
    print("  Teste o login antes de fechar esta janela. Se perder o acesso ao")
    print("  app autenticador, é só gerar um novo segredo e trocar no .env.")
    print("=" * 64)

if __name__ == "__main__":
    main()
