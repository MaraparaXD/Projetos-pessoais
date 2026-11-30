"""Cadastra o webhook da Ashley na Meta (rode DEPOIS que o domínio público estiver respondendo).

Uso (VPS):  cd /opt/ashley && venv/bin/python registrar_webhook_meta.py
Lê WA_TOKEN, WA_APP_SECRET, VERIFY_TOKEN, URL_PUBLICA, META_APP_ID, META_WABA_ID do .env.
"""
import os
import sys
import httpx
from dotenv import dotenv_values

cfg = {**dotenv_values(".env"), **os.environ}   # arquivo .env ou variáveis do container
G = "https://graph.facebook.com/v21.0"
app_id, secret = cfg["META_APP_ID"], cfg["WA_APP_SECRET"]
callback = cfg["URL_PUBLICA"].rstrip("/") + "/webhook"
verify = cfg["VERIFY_TOKEN"]

print(f"1) Conferindo se {callback} responde ao handshake da Meta...")
r = httpx.get(callback, params={"hub.mode": "subscribe", "hub.verify_token": verify,
                                "hub.challenge": "ok123"}, timeout=15)
if r.status_code != 200 or r.text.strip() != "ok123":
    sys.exit(f"   FALHOU ({r.status_code}). O domínio ainda não chega na Ashley — confira o túnel/DNS.")
print("   ok")

print("2) Cadastrando o webhook no app (campo: messages)...")
r = httpx.post(f"{G}/{app_id}/subscriptions", data={
    "object": "whatsapp_business_account", "callback_url": callback,
    "verify_token": verify, "fields": "messages",
    "access_token": f"{app_id}|{secret}"}, timeout=20)
print("  ", r.status_code, r.text[:300])

print("3) Inscrevendo o app na conta WhatsApp Business...")
r = httpx.post(f"{G}/{cfg['META_WABA_ID']}/subscribed_apps",
               headers={"Authorization": f"Bearer {cfg['WA_TOKEN']}"}, timeout=20)
print("  ", r.status_code, r.text[:300])
