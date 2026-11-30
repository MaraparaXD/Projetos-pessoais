"""Gera o bundle compilado da base neutra com o campo de foto do produto."""
from pathlib import Path
import hashlib
import os
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "painel-app/painel-d0fa5e04a9.js"
DEST = ROOT / "painel-app/painel-produto-foto.js"
NPX = "npx.cmd" if os.name == "nt" else "npx"

formatted = subprocess.run(
    [NPX, "--yes", "prettier@3.10.1", "--parser", "babel"],
    input=BASE.read_bytes(), capture_output=True, check=True
).stdout.decode("utf-8")
source = formatted


def block(name):
    match = re.search(r"^function " + name + r"\(", source, re.M)
    assert match, name
    closing = re.search(r"^}[ \t]*$", source[match.start():], re.M)
    assert closing, name
    end = match.start() + closing.end()
    return match.start(), end, source[match.start():end]


def transform(name, callback):
    global source
    start, end, old = block(name)
    new = callback(old)
    assert new != old, name
    source = source[:start] + new + source[end:]


def product_photos(body):
    edits = [
        ("ativo: !0,\n    },", "ativo: !0,\n      url_imagem: null, foto_arquivo: null, foto_erro: ``, remover_foto: false,\n    },"),
        ("[s, c] = (0, _.useState)(o),", "[s, c] = (0, _.useState)(o),\n    photoSending = (0, _.useRef)(false),"),
        ("u = () => {\n      (c(o)", "u = () => {\n      if (photoSending.current) return;\n      (c(o)"),
        ("d = (e) => {\n      (c({", "d = (e) => {\n      if (photoSending.current) return;\n      (c({"),
        ("ativo: !!e.ativo,\n      }),", "ativo: !!e.ativo,\n        url_imagem: e.url_imagem || null, foto_arquivo: null, foto_erro: ``, remover_foto: false,\n      }),"),
        ("if (!s.nome.trim()) return F(`Informe o nome do produto.`, !0);\n      try {\n        (await j(`/api/produtos`, {",
         "if (!s.nome.trim()) return F(`Informe o nome do produto.`, !0);\n      if (photoSending.current) return;\n      photoSending.current = true;\n      try {\n        (await AshleySaveProduct({"),
        ("} catch (e) {\n        F(e.message, !0);\n      }\n    },\n    p =",
         "} catch (e) {\n        F(e.message, !0);\n      } finally { photoSending.current = false; }\n    },\n    p ="),
        ("          (0, P.jsx)(L, {\n            rotulo: `Descrição`,", """          (0, P.jsx)(AshleyProductPhoto, {
            file: s.foto_arquivo, current: s.url_imagem, removed: s.remover_foto, error: s.foto_erro,
            onChange: (file, error) => c(previous => ({...previous, foto_arquivo: file, foto_erro: error, remover_foto: false})),
            onRemove: () => c(previous => ({...previous, foto_arquivo: null, foto_erro: ``, remover_foto: !!previous.url_imagem})),
            onRestore: () => c(previous => ({...previous, foto_arquivo: null, foto_erro: ``, remover_foto: false}))
          }),
          (0, P.jsx)(L, {
            rotulo: `Descrição`,""")
    ]
    for old, new in edits:
        assert body.count(old) == 1, (old[:80], body.count(old))
        body = body.replace(old, new, 1)
    return body


transform("sr", product_photos)
insertion = source.index("\nfunction tn(")
component = (ROOT / "frontend/produto-foto.js").read_text(encoding="utf-8")
source = source[:insertion] + "\n" + component + "\n" + source[insertion:]

readable = ROOT / "painel-app/painel-produto-foto.readable.js"
readable.write_text(source, encoding="utf-8")
subprocess.run(["node", "--check", str(readable)], check=True)
subprocess.run([
    NPX, "--yes", "esbuild@0.28.2", str(readable), "--minify", "--format=esm",
    "--target=es2022", f"--outfile={DEST}"
], check=True)
subprocess.run(["node", "--check", str(DEST)], check=True)
readable.unlink()

html = (ROOT / "painel-app/index.html").read_text(encoding="utf-8")
html = re.sub(r"/painel-app/painel-[a-z0-9]+\.js", "/painel-app/painel-produto-foto.js", html, count=1)
html = re.sub(r'\s*<link rel="stylesheet" href="/painel-app/produto-foto\.css\?v=[a-f0-9]+">', "", html)
css = (ROOT / "frontend/produto-foto.css").read_bytes()
css_name = "produto-foto.css?v=" + hashlib.sha256(css).hexdigest()[:12]
html = html.replace("</head>", f'  <link rel="stylesheet" href="/painel-app/{css_name}">\n</head>')
(ROOT / "painel-app/index.html").write_text(html, encoding="utf-8")
(ROOT / "painel-app/produto-foto.css").write_bytes(css)
print(hashlib.sha256(DEST.read_bytes()).hexdigest())
