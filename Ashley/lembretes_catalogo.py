"""Lembretes automáticos por visita: WhatsApp e Web Push, sem dados do cartão."""
import base64
import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit


def validar_inscricao(dados):
    if not isinstance(dados, dict):
        raise ValueError("Inscrição de notificações inválida.")
    endpoint = dados.get("endpoint", "")
    if not isinstance(endpoint, str) or len(endpoint) > 2048:
        raise ValueError("Endereço de notificações inválido.")
    url = urlsplit(endpoint)
    host = url.hostname or ""
    permitido = host in {"fcm.googleapis.com", "android.googleapis.com",
                         "updates.push.services.mozilla.com", "web.push.apple.com"}
    permitido = permitido or host.endswith(".notify.windows.com")
    if (not permitido or url.scheme != "https" or url.username or url.password
            or url.fragment or url.port not in (None, 443)):
        raise ValueError("Serviço de notificações não reconhecido.")
    keys = dados.get("keys")
    if not isinstance(keys, dict):
        raise ValueError("Chaves de notificações inválidas.")
    for nome, tamanho in (("p256dh", 65), ("auth", 16)):
        valor = keys.get(nome, "")
        try:
            if not isinstance(valor, str) or len(valor) > 128:
                raise ValueError()
            raw = base64.b64decode(valor + "=" * (-len(valor) % 4), altchars=b"-_", validate=True)
            if len(raw) != tamanho or (nome == "p256dh" and raw[0] != 4):
                raise ValueError()
        except (ValueError, TypeError):
            raise ValueError("Chaves de notificações inválidas.") from None
    return {"endpoint": endpoint, "keys": {k: keys[k] for k in ("p256dh", "auth")}}


class FalhaPush(Exception):
    def __init__(self, status=None):
        self.status = status


class FilaLembretes:
    def __init__(self, caminho, atraso=1800, relogio=time.time):
        self.caminho = Path(caminho)
        self.atraso = atraso
        self.relogio = relogio
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with self.conexao() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("""CREATE TABLE IF NOT EXISTS lembretes (
                id TEXT PRIMARY KEY, token TEXT NOT NULL, telefone TEXT NOT NULL,
                endpoint TEXT NOT NULL, inscricao TEXT NOT NULL,
                criado REAL NOT NULL, expira REAL NOT NULL, agendado REAL NOT NULL,
                ativo INTEGER NOT NULL DEFAULT 1, consentimento INTEGER NOT NULL DEFAULT 1,
                concluido INTEGER NOT NULL DEFAULT 0,
                enviado REAL, tentativas INTEGER NOT NULL DEFAULT 0,
                lease REAL NOT NULL DEFAULT 0, versao INTEGER NOT NULL DEFAULT 0)""")
            con.execute("CREATE INDEX IF NOT EXISTS lembretes_agendados ON lembretes(ativo, agendado)")
            con.execute("""CREATE TABLE IF NOT EXISTS visitas (
                id TEXT PRIMARY KEY, token TEXT NOT NULL, telefone TEXT NOT NULL,
                criado REAL NOT NULL, expira REAL NOT NULL, agendado REAL NOT NULL,
                ativo INTEGER NOT NULL DEFAULT 1, concluido INTEGER NOT NULL DEFAULT 0,
                versao INTEGER NOT NULL DEFAULT 0, wa_lease REAL NOT NULL DEFAULT 0,
                wa_tentativas INTEGER NOT NULL DEFAULT 0, wa_tentado REAL,
                wa_enviado REAL, wa_estado TEXT NOT NULL DEFAULT 'pendente')""")
            con.execute("CREATE INDEX IF NOT EXISTS visitas_agendadas ON visitas(ativo, agendado)")
        os.chmod(self.caminho, 0o600)

    @contextmanager
    def conexao(self):
        con = sqlite3.connect(self.caminho, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def registrar(self, token, telefone, expira, inscricao, desde=None):
        inscricao = validar_inscricao(inscricao)
        agora = self.relogio()
        if expira <= agora + self.atraso:
            raise ValueError("Este link expira antes do lembrete. Peça um novo catálogo no WhatsApp.")
        codigo = hashlib.sha256((token + "\n" + inscricao["endpoint"]).encode()).hexdigest()
        with self.conexao() as con:
            con.execute("BEGIN IMMEDIATE")
            quantidade = con.execute("SELECT COUNT(*) FROM lembretes WHERE telefone=? AND expira>? AND endpoint<>?",
                                     (telefone, agora, inscricao["endpoint"])).fetchone()[0]
            if quantidade >= 5:
                raise ValueError("Limite de aparelhos para este catálogo atingido.")
            # Um novo link no mesmo aparelho substitui o lembrete anterior.
            con.execute("UPDATE lembretes SET ativo=0, versao=versao+1 WHERE endpoint=? AND id<>?",
                        (inscricao["endpoint"], codigo))
            con.execute("""INSERT INTO lembretes
                (id, token, telefone, endpoint, inscricao, criado, expira, agendado)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET inscricao=excluded.inscricao,
                agendado=excluded.agendado, versao=lembretes.versao+1, consentimento=1,
                ativo=CASE WHEN lembretes.concluido=0 AND lembretes.enviado IS NULL THEN 1 ELSE 0 END
                """, (codigo, token, telefone, inscricao["endpoint"], json.dumps(inscricao),
                       agora if desde is None else desde, expira, agora + self.atraso))
        return codigo

    def atividade(self, codigo, token, tem_itens):
        with self.conexao() as con:
            con.execute("""UPDATE lembretes SET ativo=?, agendado=?, versao=versao+1
                WHERE id=? AND token=? AND concluido=0 AND consentimento=1 AND enviado IS NULL""",
                (int(tem_itens), self.relogio() + self.atraso, codigo, token))

    def cancelar(self, codigo, token):
        with self.conexao() as con:
            con.execute("UPDATE lembretes SET ativo=0, consentimento=0, versao=versao+1 WHERE id=? AND token=?",
                        (codigo, token))

    def concluir(self, telefone):
        with self.conexao() as con:
            a = con.execute("UPDATE lembretes SET ativo=0, concluido=1, versao=versao+1 WHERE telefone=? AND concluido=0",
                            (telefone,)).rowcount
            b = con.execute("UPDATE visitas SET ativo=0, concluido=1, versao=versao+1 WHERE telefone=? AND concluido=0",
                            (telefone,)).rowcount
        return bool(a or b)

    def visitar(self, token, telefone, expira, desde):
        agora = self.relogio()
        codigo = hashlib.sha256(token.encode()).hexdigest()
        if expira <= agora + self.atraso:
            return codigo, False
        with self.conexao() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("UPDATE visitas SET ativo=0, versao=versao+1 WHERE telefone=? AND id<>?",
                        (telefone, codigo))
            con.execute("""INSERT INTO visitas (id,token,telefone,criado,expira,agendado)
                VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                agendado=excluded.agendado, versao=visitas.versao+1, ativo=1
                WHERE visitas.concluido=0""", (codigo, token, telefone, desde, expira, agora+self.atraso))
        return codigo, self.estado_visita(codigo, token)

    def atividade_visita(self, codigo, token):
        with self.conexao() as con:
            con.execute("""UPDATE visitas SET agendado=?, versao=versao+1
                WHERE id=? AND token=? AND ativo=1 AND concluido=0""",
                (self.relogio()+self.atraso, codigo, token))

    def estado_visita(self, codigo, token):
        with self.conexao() as con:
            row = con.execute("SELECT * FROM visitas WHERE id=? AND token=?", (codigo, token)).fetchone()
        return bool(row and row['ativo'] and not row['concluido'] and row['expira'] > self.relogio())

    def processar_whatsapp(self, enviar, pedido_concluido, janela_aberta):
        """Uma tentativa por visita, no máximo uma por telefone em 24h; sem disparo retroativo."""
        enviados = 0
        for _ in range(10):
            agora = self.relogio()
            with self.conexao() as con:
                con.execute("BEGIN IMMEDIATE")
                con.execute("DELETE FROM visitas WHERE expira<?", (agora-86400,))
                row = con.execute("""SELECT * FROM visitas v WHERE ativo=1 AND concluido=0
                    AND wa_tentativas=0 AND agendado<=? AND expira>? AND wa_lease<=?
                    AND NOT EXISTS(SELECT 1 FROM visitas o WHERE o.telefone=v.telefone AND o.wa_tentado>?)
                    ORDER BY agendado LIMIT 1""", (agora, agora, agora, agora-86400)).fetchone()
                if row is None: break
                row = dict(row)
                con.execute("UPDATE visitas SET wa_lease=? WHERE id=?", (agora+120, row['id']))
            try:
                if pedido_concluido(row['telefone'], row['criado']):
                    self.concluir(row['telefone'])
                    continue
                if not janela_aberta(row['telefone']):
                    with self.conexao() as con:
                        con.execute("""UPDATE visitas SET wa_tentativas=1,wa_estado='fora_janela',wa_lease=0
                            WHERE id=? AND versao=?""", (row['id'],row['versao']))
                    continue
                with self.conexao() as con:
                    # Marca antes da rede: timeouts/reinícios não duplicam mensagens já aceitas pela Meta.
                    marcado = con.execute("""UPDATE visitas SET wa_tentativas=1,wa_tentado=?,wa_estado='enviando'
                        WHERE id=? AND versao=? AND ativo=1 AND concluido=0 AND wa_tentativas=0""",
                        (self.relogio(),row['id'],row['versao'])).rowcount
                if not marcado: continue
                sucesso = bool(enviar(row['telefone'],row['token'],row['criado']))
                with self.conexao() as con:
                    con.execute("UPDATE visitas SET wa_enviado=?,wa_estado=?,wa_lease=0 WHERE id=?",
                                (self.relogio() if sucesso else None,'enviado' if sucesso else 'nao_enviado',row['id']))
                enviados += int(sucesso)
            except Exception:
                # Antes da rede, uma consulta indisponível apenas adia o trabalho.
                # Após marcar a tentativa, não arrisca um segundo envio ambíguo.
                with self.conexao() as con:
                    con.execute("UPDATE visitas SET wa_lease=?,wa_estado=CASE WHEN wa_tentativas=1 THEN 'falha' ELSE wa_estado END WHERE id=?",
                                (self.relogio()+60,row['id']))
        return enviados

    def estado(self, codigo, token):
        with self.conexao() as con:
            row = con.execute("SELECT * FROM lembretes WHERE id=? AND token=?", (codigo, token)).fetchone()
        return bool(row and row["ativo"] and not row["concluido"] and row["expira"] > self.relogio())

    def _reservar(self):
        agora = self.relogio()
        with self.conexao() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("DELETE FROM lembretes WHERE expira < ?", (agora - 86400,))
            row = con.execute("""SELECT * FROM lembretes l WHERE ativo=1 AND concluido=0
                AND enviado IS NULL AND tentativas<3 AND agendado<=? AND expira>?
                AND lease<=? AND NOT EXISTS (SELECT 1 FROM lembretes outro
                    WHERE outro.telefone=l.telefone AND outro.enviado>?)
                ORDER BY agendado LIMIT 1""", (agora, agora, agora, agora - 86400)).fetchone()
            if row:
                con.execute("UPDATE lembretes SET lease=? WHERE id=?", (agora + 90, row["id"]))
                return dict(row)

    def processar(self, enviar, pedido_concluido):
        """Até dez envios por ciclo, sem manter conexão ou transação durante a rede."""
        enviados = 0
        for _ in range(10):
            row = self._reservar()
            if not row:
                break
            try:
                if pedido_concluido(row["telefone"], row["criado"]):
                    self.concluir(row["telefone"])
                    continue
                with self.conexao() as con:
                    atual = con.execute("SELECT * FROM lembretes WHERE id=?", (row["id"],)).fetchone()
                if (not atual or not atual["ativo"] or atual["concluido"]
                        or atual["versao"] != row["versao"] or atual["expira"] <= self.relogio()):
                    continue
                enviar(json.loads(row["inscricao"]), {
                    "titulo": "Seu pedido está esperando por você",
                    "texto": "Ainda não finalizou seu pedido? Toque para continuar pelo catálogo.",
                    "url": "/catalogo/" + row["token"], "token": row["token"], "id": row["id"],
                })
                with self.conexao() as con:
                    con.execute("UPDATE lembretes SET enviado=?, lease=0 WHERE id=?",
                                (self.relogio(), row["id"]))
                enviados += 1
            except Exception as exc:
                with self.conexao() as con:
                    con.execute("""UPDATE lembretes SET tentativas=tentativas+1, lease=0,
                        agendado=?, ativo=CASE WHEN ? IN (404,410) THEN 0 ELSE ativo END WHERE id=? AND versao=?""",
                        (self.relogio() + 300, getattr(exc, "status", None) or 0, row["id"],row['versao']))
        return enviados


def criar_chaves(caminho):
    """Cria uma única identidade VAPID por loja; nunca inclui a chave privada em logs."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    caminho = Path(caminho)
    if not caminho.exists():
        key = ec.generate_private_key(ec.SECP256R1())
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
        try:
            fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(pem)
        except FileExistsError:
            pass
    key = serialization.load_pem_private_key(caminho.read_bytes(), password=None)
    raw = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def transportador(caminho, origem):
    from pywebpush import webpush, WebPushException

    def enviar(inscricao, dados):
        try:
            webpush(subscription_info=inscricao, data=json.dumps(dados, ensure_ascii=False),
                    vapid_private_key=str(caminho), vapid_claims={"sub": origem},
                    ttl=300, timeout=8, headers={"Urgency": "normal"})
        except WebPushException as exc:
            raise FalhaPush(exc.response.status_code if exc.response is not None else None) from None
    return enviar
