import base64
import importlib
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lembretes_catalogo import FilaLembretes, FalhaPush, criar_chaves, validar_inscricao


def inscricao(sufixo="teste"):
    enc = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
    return {"endpoint": "https://fcm.googleapis.com/fcm/send/" + sufixo,
            "keys": {"p256dh": enc(b"\x04" + b"a" * 64), "auth": enc(b"b" * 16)}}


@pytest.fixture
def fila(tmp_path):
    agora = [100_000.0]
    queue = FilaLembretes(tmp_path / "push.sqlite3", atraso=1800, relogio=lambda: agora[0])
    return queue, agora


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "dados"))
    monkeypatch.setenv("DATABASE_URL", "postgresql://test:unused@127.0.0.1:1/never_connect")
    monkeypatch.setenv("SESSION_SECRET", "unit-test-only")
    monkeypatch.setenv("WA_TOKEN", "unit-test-not-a-real-token")
    monkeypatch.setenv("WA_PHONE_ID", "unit-test-not-a-real-phone-id")
    monkeypatch.setenv("PAINEL_PASS", "unit-test-only-password")
    monkeypatch.setenv("VERIFY_TOKEN", "unit-test-only-verify")
    app = importlib.import_module("main")
    monkeypatch.setattr(app, "_get_pool", lambda: pytest.fail("Teste tentou conectar ao banco real"))
    monkeypatch.setattr(app, "_pedido_catalogo_ja_enviado", lambda *args: False)
    monkeypatch.setattr(app, "_fila_lembretes", FilaLembretes(tmp_path / "api.sqlite3"))
    monkeypatch.setattr(app, "_chave_publica_push", "public-key-test")
    token = app.criar_link_catalogo("5592000000000").split("/catalogo/")[1]
    client = TestClient(app.app)  # Sem lifespan: nenhum agendador/serviço externo é iniciado.
    return app, client, token


def test_so_envia_apos_inatividade_e_uma_vez(fila):
    queue, agora = fila
    enviados = []
    codigo = queue.registrar("token", "cliente", agora[0] + 86400, inscricao())
    enviar = lambda sub, payload: enviados.append(payload)
    assert queue.processar(enviar, lambda *a: False) == 0
    agora[0] += 1700
    queue.atividade(codigo, "token", True)
    agora[0] += 101
    assert queue.processar(enviar, lambda *a: False) == 0
    agora[0] += 1700
    assert queue.processar(enviar, lambda *a: False) == 1
    assert queue.processar(enviar, lambda *a: False) == 0
    assert enviados[0]["url"] == "/catalogo/token"
    assert "telefone" not in enviados[0]


@pytest.mark.parametrize("acao", ["esvaziar", "desativar", "concluir", "expirar", "pedido_no_banco"])
def test_nao_notifica_carrinho_cancelado_ou_pedido_concluido(fila, acao):
    queue, agora = fila
    codigo = queue.registrar("token", "cliente", agora[0] + 86400, inscricao())
    if acao == "esvaziar": queue.atividade(codigo, "token", False)
    if acao == "desativar":
        queue.cancelar(codigo, "token")
        queue.atividade(codigo, "token", True)  # Outra aba não pode desfazer a recusa.
    if acao == "concluir":
        queue.concluir("cliente")
        queue.atividade(codigo, "token", True)  # heartbeat atrasado não reativa pedido.
    agora[0] += 90000 if acao == "expirar" else 1801
    assert queue.processar(lambda *a: pytest.fail("Push indevido"), lambda *a: acao == "pedido_no_banco") == 0


def test_persistencia_e_concorrencia_sem_envio_duplicado(fila):
    queue, agora = fila
    queue.registrar("token", "cliente", agora[0] + 86400, inscricao())
    reiniciada = FilaLembretes(queue.caminho, atraso=1800, relogio=lambda: agora[0])
    agora[0] += 1801
    enviados = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda q: q.processar(lambda *a: enviados.append(True), lambda *a: False), [queue, reiniciada]))
    assert enviados == [True]


def test_atividade_durante_verificacao_cancela_job_reservado(fila):
    queue, agora = fila
    codigo = queue.registrar("token", "cliente", agora[0] + 86400, inscricao())
    agora[0] += 1801
    def consulta(*args):
        queue.atividade(codigo, "token", True)
        return False
    assert queue.processar(lambda *a: pytest.fail("Job ficou obsoleto"), consulta) == 0


def test_inscricao_expirada_e_retentativas_limitadas(fila):
    queue, agora = fila
    codigo = queue.registrar("token", "cliente", agora[0] + 86400, inscricao())
    agora[0] += 1801
    def invalida(*args): raise FalhaPush(410)
    queue.processar(invalida, lambda *a: False)
    assert not queue.estado(codigo, "token")
    codigo = queue.registrar("outro", "outro-cliente", agora[0] + 86400, inscricao("outro"))
    agora[0] += 1801
    tentativas = []
    def indisponivel(*args):
        tentativas.append(1)
        raise FalhaPush(503)
    for _ in range(5):
        queue.processar(indisponivel, lambda *a: False)
        agora[0] += 301
    assert len(tentativas) == 3


def test_cooldown_por_cliente_e_substituicao_de_link(fila):
    queue, agora = fila
    anterior = queue.registrar("primeiro", "cliente", agora[0] + 86400, inscricao())
    queue.registrar("novo", "cliente", agora[0] + 86400, inscricao())
    assert not queue.estado(anterior, "primeiro")
    agora[0] += 1801
    enviados = []
    queue.processar(lambda *a: enviados.append(1), lambda *a: False)
    queue.registrar("terceiro", "cliente", agora[0] + 86400, inscricao("aparelho2"))
    agora[0] += 1801
    queue.processar(lambda *a: enviados.append(1), lambda *a: False)
    assert len(enviados) == 1


@pytest.mark.parametrize("endpoint", ["http://fcm.googleapis.com/x", "https://127.0.0.1/x",
    "https://169.254.169.254/", "https://fcm.googleapis.com.evil.test/x",
    "https://fcm.googleapis.com:8443/x", "https://user:pass@fcm.googleapis.com/x"])
def test_provedor_push_nao_pode_ser_endpoint_arbitrario(endpoint):
    dados = inscricao(); dados["endpoint"] = endpoint
    with pytest.raises(ValueError): validar_inscricao(dados)


def test_chaves_persistem_e_inscricao_malformada_rejeitada(tmp_path):
    path = tmp_path / "private.pem"
    primeira = criar_chaves(path)
    assert primeira == criar_chaves(path)
    dados = inscricao(); dados["keys"]["auth"] = "!!!"
    with pytest.raises(ValueError): validar_inscricao(dados)


def test_api_exige_token_consentimento_e_carrinho(api):
    app, client, token = api
    body = {"token": token, "inscricao": inscricao(), "tem_itens": True}
    assert client.post("/api/publico/lembrete/inscricao", json=body).status_code == 400
    body["consentimento"] = True
    r = client.post("/api/publico/lembrete/inscricao", json=body)
    assert r.status_code == 200
    codigo = r.json()["id"]
    assert client.post("/api/publico/lembrete/estado", json={"token": token, "id": codigo}).json()["ativo"]
    assert client.post("/api/publico/lembrete/atividade", json={"token": token, "id": codigo, "tem_itens": False}).status_code == 200
    assert not client.post("/api/publico/lembrete/estado", json={"token": token, "id": codigo}).json()["ativo"]
    body["token"] = "invalido"
    assert client.post("/api/publico/lembrete/inscricao", json=body).status_code == 403
    assert client.post("/api/publico/lembrete/inscricao", content=b"x" * 8193).status_code == 413


def test_api_nao_reinscreve_pedido_ja_concluido(api, monkeypatch):
    app, client, token = api
    monkeypatch.setattr(app, "_pedido_catalogo_ja_enviado", lambda *a: True)
    r = client.post("/api/publico/lembrete/inscricao", json={"token": token,
        "inscricao": inscricao(), "tem_itens": True, "consentimento": True})
    assert r.status_code == 409


@pytest.mark.parametrize("texto", ["á" * 10000, "amor\n" * 2000, "💐" * 5000])
def test_cartao_guarda_10k_sem_truncar(api, texto):
    app, _, _ = api
    dados = {"tipo": "retirada", "retirada_nome": "Teste", "retirada_horario": "10h",
             "cartao": {"mensagem": texto}}
    assert app._validar_entrega(dados)["cartao"]["mensagem"] == texto.strip()


def test_pedido_aceita_10k_cancela_lembrete_e_rejeita_excesso(api, monkeypatch):
    app, client, token = api
    texto = "a" * 10000
    itens = [{"produto_id": 1, "qtd": 1, "nome": "Buquê", "preco": 100}]
    capturado = {}
    def criar(telefone, itens, prazo, obs, entrega, canal='catalogo'):
        capturado.update(entrega)
        return {"pedido_id": 1, "itens": itens, "total": 100,
                "recusados": [], "grande_quantidade": False, "regime_especial": False, "taxa_regime_especial": 0}
    async def nunca_enviar_whatsapp(*a): return True
    monkeypatch.setattr(app, "db_validar_carrinho", lambda *a: (itens, 100, 30, []))
    monkeypatch.setattr(app, "db_criar_pedido", criar)
    monkeypatch.setattr(app, "obter_sessao", lambda *a: {})
    for nome in ["_entrar_na_fila", "salvar_sessao", "registrar_mensagem"]:
        monkeypatch.setattr(app, nome, lambda *a: None)
    monkeypatch.setattr(app, "enviar_mensagem_meta", nunca_enviar_whatsapp)
    telefone = app.ler_token_catalogo(token)
    codigo = app._fila_lembretes.registrar(token, telefone, __import__('time').time() + 86400, inscricao())
    body = {"token": token, "itens": itens, "entrega": {"tipo": "retirada", "retirada_nome": "Teste",
            "retirada_horario": "10h", "cartao": {"mensagem": texto}}}
    assert client.post("/api/publico/pedido", json=body).status_code == 200
    assert capturado["cartao"]["mensagem"] == texto
    assert not app._fila_lembretes.estado(codigo, token)
    body["entrega"]["cartao"]["mensagem"] += "a"
    assert client.post("/api/publico/pedido", json=body).status_code == 400


def test_worker_e_manifesto_tem_escopo_catalogo(api):
    _, client, token = api
    r = client.get("/catalogo-sw.js")
    assert r.status_code == 200 and r.headers["service-worker-allowed"] == "/catalogo/"
    manifest = client.get("/api/publico/catalogo-manifesto", params={"token": token}).json()
    assert manifest["display"] == "standalone" and manifest["start_url"] == "/catalogo/" + token
