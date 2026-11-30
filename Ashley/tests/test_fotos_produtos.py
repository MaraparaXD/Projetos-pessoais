import asyncio
import base64
from contextlib import contextmanager
import importlib
import io
from pathlib import Path
import sys

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fotos_produtos as fotos


def imagem(formato="PNG", tamanho=(120, 80), modo="RGB", exif=None):
    cor = (20, 100, 40, 100) if modo == "RGBA" else "red"
    with Image.new(modo, tamanho, cor) as arquivo:
        saida = io.BytesIO()
        arquivo.save(saida, format=formato, **({"exif": exif} if exif else {}))
        return saida.getvalue()


def foto(conteudo=None):
    dados = imagem() if conteudo is None else conteudo
    return {"conteudo_base64": base64.b64encode(dados).decode()}


@pytest.mark.parametrize("formato", ["JPEG", "PNG", "WEBP"])
def test_formatos_suportados_viram_jpeg_sem_metadados(formato):
    jpg = fotos.preparar(foto(imagem(formato)))
    with Image.open(io.BytesIO(jpg)) as arquivo:
        assert arquivo.format == "JPEG"
        assert arquivo.mode == "RGB"
        assert arquivo.size == (120, 80)
        assert not arquivo.getexif()


def test_corrige_orientacao_limita_dimensoes_e_remove_exif():
    exif = Image.Exif()
    exif[274] = 6
    exif[270] = "metadado privado fictício"
    jpg = fotos.preparar(foto(imagem("JPEG", (2400, 1200), exif=exif)))
    with Image.open(io.BytesIO(jpg)) as arquivo:
        assert arquivo.size == (800, 1600)
        assert not arquivo.getexif()
    assert b"metadado privado" not in jpg


def test_transparencia_recebe_fundo_branco():
    with Image.new("RGBA", (10, 10), (255, 0, 0, 0)) as transparente:
        buffer = io.BytesIO()
        transparente.save(buffer, format="PNG")
        dados = buffer.getvalue()
    with Image.open(io.BytesIO(fotos.preparar(foto(dados)))) as arquivo:
        assert min(arquivo.getpixel((0, 0))) >= 250


@pytest.mark.parametrize("valor", [
    None, [], {}, "abc", {"conteudo_base64": None}, {"conteudo_base64": "@@@"},
    {"conteudo_base64": ""}, foto(b"<svg onload='alert(1)'/>"), foto(b"%PDF-1.7"),
    foto(b"\x89PNG\r\n\x1a\nquebrado"), foto(imagem("GIF")),
])
def test_rejeita_conteudo_que_nao_e_foto_suportada(valor):
    with pytest.raises(HTTPException) as erro:
        fotos.preparar(valor)
    assert erro.value.status_code == 400


def test_rejeita_limite_de_bytes(monkeypatch):
    monkeypatch.setattr(fotos, "MAX_BYTES", 10)
    with pytest.raises(HTTPException) as erro:
        fotos.preparar(foto(b"12345678901"))
    assert erro.value.status_code == 413


def test_nome_interno_exclusivo_nao_sobrescreve(tmp_path, monkeypatch):
    monkeypatch.setattr(fotos.secrets, "token_hex", lambda _: "fixo")
    primeiro = fotos.gravar(tmp_path, b"original")
    with pytest.raises(FileExistsError):
        fotos.gravar(tmp_path, b"novo")
    assert primeiro.read_bytes() == b"original"


@pytest.fixture
def api(tmp_path, monkeypatch):
    configuracao = {
        "DATA_DIR": str(tmp_path), "DATABASE_URL": "postgresql://teste:inutil@127.0.0.1:1/nunca",
        "WA_TOKEN": "token-ficticio", "WA_PHONE_ID": "numero-ficticio", "URL_PUBLICA": "https://loja.example",
    }
    for chave, valor in configuracao.items():
        monkeypatch.setenv(chave, valor)
    modulo = importlib.import_module("main")
    monkeypatch.setattr(modulo, "_get_pool", lambda: pytest.fail("Conexão real proibida"))
    monkeypatch.setattr(modulo, "PRODUTOS_IMAGENS_DIR", tmp_path / "fotos")
    monkeypatch.setattr(modulo, "URL_PUBLICA", "https://loja.example")
    modulo.app.dependency_overrides = {modulo.exigir_administrador: lambda: "admin-ficticio"}
    comandos = []
    controle = {"existe": True, "erro": None}

    class Cursor:
        def execute(self, consulta, parametros=()):
            comandos.append((consulta, parametros))
            if controle["erro"]:
                raise controle["erro"]

        def fetchone(self):
            if comandos[-1][0].startswith("SELECT"):
                return None
            return (91,) if controle["existe"] else None

    @contextmanager
    def cursor(**_):
        yield Cursor()

    async def db(tarefa, *args, **kwargs):
        return await asyncio.to_thread(tarefa, *args, **kwargs)

    monkeypatch.setattr(modulo, "db_cursor", cursor)
    monkeypatch.setattr(modulo, "db", db)
    yield modulo, TestClient(modulo.app), comandos, controle
    modulo.app.dependency_overrides = {}


def produto(**campos):
    return {"nome": "Produto fictício", "preco": 100, "estoque": 3, **campos}


def test_cadastra_produto_e_foto_na_mesma_operacao(api):
    modulo, cliente, comandos, _ = api
    resposta = cliente.post("/api/produtos", json=produto(foto=foto()))
    assert resposta.status_code == 200
    arquivo, = modulo.PRODUTOS_IMAGENS_DIR.iterdir()
    parametros = next(p for q, p in comandos if "INSERT INTO produtos" in q)
    assert parametros[8] == "https://loja.example/produtos-imagens/" + arquivo.name
    with Image.open(arquivo) as salva:
        assert salva.format == "JPEG"


@pytest.mark.parametrize("extra, altera", [
    ({}, False), ({"remover_foto": False}, False), ({"remover_foto": True}, True),
    ({"url_imagem": "https://loja.example/legado.jpg"}, True),
])
def test_edicao_preserva_ou_altera_foto_explicitamente(api, extra, altera):
    _, cliente, comandos, _ = api
    assert cliente.post("/api/produtos", json=produto(id=91, **extra)).status_code == 200
    parametros = next(p for q, p in comandos if "UPDATE produtos SET" in q)
    assert parametros[9] is altera
    if extra.get("remover_foto"):
        assert parametros[10] is None


@pytest.mark.parametrize("falha, status", [("ausente", 404), ("duplicado", 409)])
def test_falha_remove_apenas_upload_nao_associado(api, falha, status):
    modulo, cliente, _, controle = api
    modulo.PRODUTOS_IMAGENS_DIR.mkdir()
    antigo = modulo.PRODUTOS_IMAGENS_DIR / "compartilhado.jpg"
    antigo.write_bytes(b"preservar")
    if falha == "ausente":
        controle["existe"] = False
    else:
        controle["erro"] = modulo.psycopg2.errors.UniqueViolation()
    resposta = cliente.post("/api/produtos", json=produto(id=91, foto=foto()))
    assert resposta.status_code == status
    assert list(modulo.PRODUTOS_IMAGENS_DIR.iterdir()) == [antigo]


def test_foto_invalida_nao_altera_banco(api):
    modulo, cliente, comandos, _ = api
    resposta = cliente.post("/api/produtos", json=produto(foto=foto(b"invalido")))
    assert resposta.status_code == 400
    assert comandos == []
    assert not modulo.PRODUTOS_IMAGENS_DIR.exists()


def test_corpo_grande_e_limitado_durante_leitura(api, monkeypatch):
    _, cliente, comandos, _ = api
    monkeypatch.setattr(fotos, "MAX_CORPO", 64)
    resposta = cliente.post("/api/produtos", content=iter([b"{" * 32, b"x" * 33]))
    assert resposta.status_code == 413
    assert comandos == []


def test_requer_sessao_administrativa(api):
    modulo, cliente, comandos, _ = api
    modulo.app.dependency_overrides = {}
    resposta = cliente.post("/api/produtos", json=produto(foto=foto()))
    assert resposta.status_code == 401
    assert comandos == []
