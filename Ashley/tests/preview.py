"""Prévia isolada para QA: produtos e pedidos fictícios, sem PostgreSQL/WhatsApp."""
import base64
import json
import sys
import time
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lembretes_catalogo import criar_chaves

app = FastAPI()
PASTA = ROOT / 'output' / 'qa'
PASTA.mkdir(parents=True, exist_ok=True)
CHAVE = criar_chaves(PASTA / 'qa-private.pem')
TOKEN = base64.urlsafe_b64encode(f'qa-only|{int(time.time()) + 86400}|not-a-production-token'.encode()).decode().rstrip('=')
EVENTOS = []


@app.get('/catalogo/{token}')
def pagina(token: str): return FileResponse(ROOT / 'catalogo.html')


@app.get('/catalogo-lembretes.js')
def script(): return FileResponse(ROOT / 'catalogo-lembretes.js', media_type='application/javascript')


@app.get('/catalogo-sw.js')
def worker():
    return FileResponse(ROOT / 'catalogo-sw.js', media_type='application/javascript',
                        headers={'Service-Worker-Allowed': '/catalogo/'})


@app.get('/api/publico/catalogo')
def dados():
    return {'itens': [{'id': 1, 'nome': 'Buquê de demonstração', 'categoria': 'Buquês',
        'preco': 80, 'preco_original':100, 'desconto_unitario':20, 'campanha_desconto':{'id':1,'versao':1,'nome':'Oferta QA'}, 'disponivel': 20, 'estoque': 20, 'descricao': 'Produto fictício para QA.',
        'prazo_min': 30, 'imagem_url': None, 'destaque': True}], 'fretes': [],
        'whatsapp': '5500000000000', 'politica': '', 'reserva_minutos': 30}


@app.get('/api/publico/lembrete/config')
def config(): return {'disponivel': True, 'chave_publica': CHAVE, 'minutos': 30}


@app.get('/api/publico/catalogo-manifesto')
def manifesto(token: str):
    return JSONResponse({'name': 'QA Catálogo', 'start_url': '/catalogo/' + token,
        'scope': '/catalogo/', 'display': 'standalone'}, media_type='application/manifest+json')


@app.post('/api/publico/lembrete/{acao}')
async def lembrete(acao: str, request: Request):
    dados = await request.json()
    EVENTOS.append({'acao': acao, 'dados': dados})
    if acao == 'visita': return {'id':'qa-visita','ativo':True,'minutos':30}
    if acao == 'visita-estado': return {'ativo':True}
    if acao == 'inscricao': return {'id': 'qa-subscription'}
    if acao == 'estado': return {'ativo': False}
    return {'ok': True}


@app.post('/api/publico/pedido')
async def pedido(request: Request):
    dados = await request.json()
    EVENTOS.append({'acao': 'pedido', 'tamanho_cartao': len(dados['entrega'].get('cartao', {}).get('mensagem', ''))})
    return {'status': 'ok', 'pedido': 'QA', 'total': 100, 'reserva_minutos': 30, 'ajustes': []}


@app.get('/qa/eventos')
def eventos(): return EVENTOS


@app.get('/painel-app/{nome}')
def logo(nome: str):
    p = PASTA / nome
    return FileResponse(p) if p.is_file() else JSONResponse({}, status_code=404)


if __name__ == '__main__':
    print('QA_URL=http://127.0.0.1:8767/catalogo/' + TOKEN, flush=True)
    uvicorn.run(app, host='127.0.0.1', port=8767, log_level='warning')
