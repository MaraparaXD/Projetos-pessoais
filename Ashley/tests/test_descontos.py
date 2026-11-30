from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
import descontos as d
from test_catalogo import api

AGORA = datetime(2026, 11, 27, 15, tzinfo=timezone.utc)
PRODUTO = {'id': 1, 'preco': Decimal('120.00'), 'categoria': 'Rosas'}


def campanha(**kwargs):
    base = dict(nome='Black Friday', tipo='percentual', valor='10', alcance='todos',
                inicio=(AGORA-timedelta(days=1)).isoformat(), fim=(AGORA+timedelta(days=1)).isoformat(),
                canais=['catalogo', 'whatsapp'], estado='publicada', produtos=[], categorias=[], exclusoes=[])
    base.update(kwargs)
    return dict(d.validar(base), id=kwargs.get('id', 1), versao=kwargs.get('versao', 1))


@pytest.mark.parametrize('alcance,selecao,esperado', [
    ('todos', {},108), ('categorias', {'categorias':['Rosas']},108),
    ('categorias', {'categorias':['Vasos']},120), ('produtos', {'produtos':[1]},108),
    ('produtos', {'produtos':[2]},120), ('todos', {'exclusoes':[1]},120)])
def test_alcances_e_exclusoes(alcance, selecao, esperado):
    assert d.precificar(PRODUTO,[campanha(alcance=alcance,**selecao)],agora=AGORA)['preco']==esperado


def test_melhor_oferta_sem_acumulo_empate_especificidade_e_ordem():
    geral=campanha(id=1,valor=10)
    categoria=campanha(id=2,valor=20,alcance='categorias',categorias=['Rosas'])
    produto=campanha(id=3,valor=24,tipo='fixo',alcance='produtos',produtos=[1])
    for ofertas in ([geral,categoria,produto],[produto,categoria,geral]):
        p=d.precificar(PRODUTO,ofertas,agora=AGORA)
        assert p['preco']==96 and p['campanha_desconto']['id']==3
    assert PRODUTO['preco']==Decimal('120.00')


@pytest.mark.parametrize('alteracao', [dict(estado='rascunho'), dict(estado='pausada'),
    dict(inicio=(AGORA+timedelta(seconds=1)).isoformat()),dict(fim=AGORA.isoformat()),dict(canais=['balcao'])])
def test_datas_estado_e_canais(alteracao):
    assert d.precificar(PRODUTO,[campanha(**alteracao)],agora=AGORA)['preco']==120


def test_limites_de_vigencia_timezone_e_centavos():
    c=campanha(inicio='2026-11-27T12:00:00-03:00',fim='2026-11-27T12:01:00-03:00',valor=15)
    p=d.precificar(dict(PRODUTO,preco='10.10'),[c],agora=AGORA)
    assert p['preco']==8.59 and p['desconto_unitario']==1.51
    assert d.dinheiro(p['preco'])*3==Decimal('25.77')
    assert d.situacao(c,AGORA)=='ativa'
    assert d.situacao(c,AGORA+timedelta(minutes=1))=='encerrada'


def test_incluso_zero_e_preco_base_reduzido():
    c=campanha(tipo='fixo',valor=130)
    assert d.precificar(PRODUTO,[c],agora=AGORA)['preco']==120
    p=d.precificar(PRODUTO,[campanha()],agora=AGORA,incluso=True)
    assert p['preco']==0 and p['preco_original']==0 and p['campanha_desconto'] is None
    assert d.precificar(dict(PRODUTO,preco=0),[campanha()],agora=AGORA)['preco']==0


@pytest.mark.parametrize('dados', [dict(valor='NaN'),dict(valor='Infinity'),dict(valor=0),dict(valor=-1),
    dict(valor=100),dict(tipo='inexistente'),dict(alcance='categorias'),dict(alcance='produtos'),
    dict(produtos=[True]),dict(produtos=[-1]),dict(canais=[]),dict(canais=['sms']),
    dict(inicio='2026-01-01T00:00'),dict(fim='2020-01-01T00:00:00Z'),dict(estado='ativa')])
def test_rejeita_configuracao_invalida(dados):
    with pytest.raises(ValueError):campanha(**dados)


def test_snapshot_nao_depende_de_edicoes_e_aumento_exige_confirmacao():
    c=campanha()
    p=d.precificar(PRODUTO,[c],agora=AGORA)
    c['nome']='Outra campanha';c['versao']=2
    assert p['campanha_desconto']==dict(id=1,versao=1,nome='Black Friday')
    with pytest.raises(d.PrecoAlterado):d.conferir_preco(120,108)
    d.conferir_preco(108,120)
    assert p['preco']==108


def test_apis_exigem_sessao_e_papel_de_administrador(api,monkeypatch):
    main,client,_=api
    assert client.get('/api/campanhas').status_code==401
    assert client.post('/api/campanhas',json=campanha()).status_code==401
    main.app.dependency_overrides[main.verificar_credenciais]=lambda:'vendedor-teste'
    async def vendedor(_):return 'vendedor'
    monkeypatch.setattr(main,'obter_papel',vendedor)
    try:
        assert client.get('/api/campanhas').status_code==403
        assert client.post('/api/campanhas/previa',json=campanha()).status_code==403
    finally:main.app.dependency_overrides.clear()


def test_origem_externa_nao_pode_salvar_campanha(api):
    main,client,_=api
    main.app.dependency_overrides[main.exigir_administrador]=lambda:'admin-teste'
    try:
        assert client.post('/api/campanhas',json=campanha(),headers={'Origin':'https://outro.example'}).status_code==403
        assert client.post('/api/campanhas',json={'nome':''}).status_code==400
    finally:main.app.dependency_overrides.clear()


def test_aumento_no_checkout_nao_cria_pedido(api,monkeypatch):
    main,client,token=api
    def conferir(*args):raise d.PrecoAlterado('Confira o preço atualizado.')
    monkeypatch.setattr(main,'db_validar_carrinho',conferir)
    monkeypatch.setattr(main,'db_criar_pedido',lambda *a:pytest.fail('Pedido criado antes da confirmação'))
    r=client.post('/api/publico/pedido',json={'token':token,'itens':[dict(produto_id=1,qtd=1,preco_conferido=108)],
        'entrega':dict(tipo='retirada',retirada_nome='QA',retirada_horario='10h')})
    assert r.status_code==409 and 'preço atualizado' in r.json()['detail']


def test_painel_autenticado_carrega_entrada_de_campanhas(api,monkeypatch,tmp_path):
    main,client,_=api
    pasta=tmp_path/'painel-app';pasta.mkdir()
    (pasta/'index.html').write_text('<html><body><div id="raiz"></div></body></html>',encoding='utf-8')
    monkeypatch.setattr(main,'PAINEL_APP',pasta)
    assert client.get('/painel',follow_redirects=False).status_code==302
    monkeypatch.setattr(main,'sessao_valida',lambda r:'qa-admin')
    resposta=client.get('/painel')
    assert resposta.status_code==200
    assert resposta.text.count('src="/painel-campanhas.js"')==1
