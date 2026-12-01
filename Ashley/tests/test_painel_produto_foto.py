from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_bundle_e_estilos_de_foto_estao_ligados_ao_painel():
    html = (ROOT / "painel-app/index.html").read_text(encoding="utf-8")
    bundle = ROOT / "painel-app/painel-produto-foto.js"
    css = ROOT / "painel-app/produto-foto.css"
    assert bundle.is_file() and css.is_file()
    assert "/painel-app/painel-produto-foto.js" in html
    assert "/painel-app/produto-foto.css?v=" in html
    assert html.count("/painel-app/produto-foto.css?v=") == 1
    codigo = bundle.read_text(encoding="utf-8")
    assert "Foto do produto" in codigo
    assert "ashley-product-photo-camera" in codigo
    assert "Escolher arquivo" in codigo
    assert 'aria-hidden":"true"' in codigo
    assert "image/jpeg" in codigo and "image/png" in codigo and "image/webp" in codigo
    assert "remover_foto" in codigo and "conteudo_base64" in codigo


def test_bundle_nao_contem_marcadores_de_cliente_ou_infraestrutura():
    textos = "\n".join(
        caminho.read_text(encoding="utf-8", errors="ignore")
        for caminho in [ROOT / "painel-app/index.html", ROOT / "painel-app/painel-produto-foto.js"]
    ).lower()
    proibidos = ["cliente-real.example", "551100000000", "/opt/clientes/cliente-real", "logo-cliente-real"]
    assert not any(item in textos for item in proibidos)
