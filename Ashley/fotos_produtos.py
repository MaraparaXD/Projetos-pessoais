"""Validação e armazenamento das fotos públicas do catálogo de produtos."""
import base64
import binascii
import io
import json
import os
from pathlib import Path
import secrets

from fastapi import HTTPException, Request
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024
MAX_CORPO = 7 * 1024 * 1024
MAX_PIXELS = 25_000_000
MAX_LADO = 1600


async def ler_cadastro(request: Request) -> dict:
    """Limita o corpo durante a leitura, inclusive sem Content-Length."""
    corpo = bytearray()
    async for parte in request.stream():
        if len(corpo) + len(parte) > MAX_CORPO:
            raise HTTPException(413, "Cadastro muito grande. Use uma foto de até 5 MB.")
        corpo.extend(parte)
    try:
        dados = json.loads(corpo)
    except (ValueError, UnicodeError):
        raise HTTPException(400, "Dados do cadastro inválidos.") from None
    if not isinstance(dados, dict):
        raise HTTPException(400, "Dados do cadastro inválidos.")
    return dados


def preparar(foto: dict) -> bytes:
    """Aceita pixels de JPG/PNG/WebP e produz JPEG orientado, sem metadados."""
    if not isinstance(foto, dict) or not isinstance(foto.get("conteudo_base64"), str):
        raise HTTPException(400, "Foto inválida. Selecione um arquivo JPG, PNG ou WebP.")
    codificado = foto["conteudo_base64"]
    if len(codificado) > 4 * ((MAX_BYTES + 2) // 3):
        raise HTTPException(413, "A foto deve ter até 5 MB.")
    try:
        conteudo = base64.b64decode(codificado, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(400, "Foto inválida. Selecione o arquivo novamente.") from None
    if not conteudo or len(conteudo) > MAX_BYTES:
        raise HTTPException(413 if conteudo else 400, "A foto deve ter entre 1 byte e 5 MB.")
    try:
        with Image.open(io.BytesIO(conteudo), formats=("JPEG", "PNG", "WEBP")) as original:
            if original.width * original.height > MAX_PIXELS:
                raise HTTPException(400, "A foto deve ter até 25 megapixels. Reduza as dimensões.")
            if getattr(original, "n_frames", 1) != 1:
                raise HTTPException(400, "Use uma foto estática, sem animação.")
            original.load()
            orientada = ImageOps.exif_transpose(original)
            try:
                orientada.thumbnail((MAX_LADO, MAX_LADO), Image.Resampling.LANCZOS)
                with Image.new("RGB", orientada.size, "white") as limpa:
                    if orientada.mode in ("RGBA", "LA") or "transparency" in orientada.info:
                        with orientada.convert("RGBA") as rgba:
                            limpa.paste(rgba, mask=rgba.getchannel("A"))
                    else:
                        with orientada.convert("RGB") as rgb:
                            limpa.paste(rgb)
                    saida = io.BytesIO()
                    limpa.save(saida, format="JPEG", quality=90, optimize=True)
                    return saida.getvalue()
            finally:
                orientada.close()
    except HTTPException:
        raise
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        raise HTTPException(400, "Não foi possível ler a foto. Use um JPG, PNG ou WebP válido.") from None


def gravar(diretorio: Path, conteudo: bytes) -> Path:
    """Usa um nome interno exclusivo; o nome enviado nunca vira caminho."""
    diretorio.mkdir(parents=True, exist_ok=True)
    destino = diretorio / ("produto-" + secrets.token_hex(16) + ".jpg")
    criado = False
    try:
        with destino.open("xb") as arquivo:
            criado = True
            arquivo.write(conteudo)
        os.chmod(destino, 0o644)
    except Exception:
        if criado:
            destino.unlink(missing_ok=True)
        raise
    return destino
