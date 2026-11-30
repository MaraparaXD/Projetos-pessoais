"""Rotas administrativas de campanhas, usando a sessão e as permissões do painel."""
from urllib.parse import urlsplit
from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from descontos import Campanhas, PrecoAlterado


def registrar(app, base, cursor, executar, administrador, sessao):
    repositorio = Campanhas(cursor)

    @app.get('/campanhas', include_in_schema=False)
    async def pagina(request: Request):
        if not sessao(request):
            return RedirectResponse('/painel', status_code=303)
        return FileResponse(base / 'campanhas.html', headers={'Cache-Control': 'no-store'})

    @app.get('/campanhas.js', include_in_schema=False)
    async def javascript():
        return FileResponse(base / 'campanhas.js', media_type='application/javascript', headers={'Cache-Control': 'no-cache'})

    @app.get('/painel-campanhas.js', include_in_schema=False)
    async def entrada():
        return FileResponse(base / 'painel-campanhas.js', media_type='application/javascript', headers={'Cache-Control': 'no-cache'})

    @app.get('/api/campanhas')
    async def listar(usuario=Depends(administrador)):
        return await executar(repositorio.listar)

    @app.get('/api/campanhas/produtos')
    async def produtos(usuario=Depends(administrador)):
        return await executar(repositorio.produtos)

    @app.get('/api/campanhas/{campanha_id}/historico')
    async def historico(campanha_id: int, usuario=Depends(administrador)):
        return await executar(repositorio.historico, campanha_id)

    async def gravar(request, usuario, campanha_id=None, previa=False):
        origem = request.headers.get('origin')
        if origem and urlsplit(origem).netloc != request.headers.get('host'):
            raise HTTPException(403, 'Origem inválida.')
        try:
            dados = await request.json()
            if previa:
                return await executar(repositorio.previa, dados)
            return await executar(repositorio.salvar, dados, usuario, campanha_id)
        except PrecoAlterado as e:
            raise HTTPException(409, str(e))
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        except LookupError as e:
            raise HTTPException(404, str(e))

    @app.post('/api/campanhas/previa')
    async def previa(request: Request, usuario=Depends(administrador)):
        return await gravar(request, usuario, previa=True)

    @app.post('/api/campanhas')
    async def criar(request: Request, usuario=Depends(administrador)):
        return await gravar(request, usuario)

    @app.put('/api/campanhas/{campanha_id}')
    async def editar(campanha_id: int, request: Request, usuario=Depends(administrador)):
        return await gravar(request, usuario, campanha_id)
