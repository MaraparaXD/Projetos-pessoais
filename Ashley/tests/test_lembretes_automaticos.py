import asyncio
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_catalogo import api, fila, inscricao
from lembretes_catalogo import FilaLembretes


def test_visita_sem_carrinho_agenda_ashley_automaticamente(fila):
    q,t=fila
    codigo,ativo=q.visitar('token','cliente',t[0]+86400,t[0])
    assert ativo and q.estado_visita(codigo,'token')
    envios=[]
    enviar=lambda *a: envios.append(a) or True
    assert q.processar_whatsapp(enviar,lambda *a:False,lambda *a:True)==0
    t[0]+=1801
    assert q.processar_whatsapp(enviar,lambda *a:False,lambda *a:True)==1
    assert q.processar_whatsapp(enviar,lambda *a:False,lambda *a:True)==0
    assert envios[0][:2]==('cliente','token')


def test_gerar_link_sem_visita_nao_envia(fila):
    q,t=fila;t[0]+=1801
    assert q.processar_whatsapp(lambda *a: (_ for _ in ()).throw(AssertionError()),lambda *a:False,lambda *a:True)==0


def test_atividade_adia_ambos_e_conclusao_cancela_ambos(fila):
    q,t=fila
    visita,_=q.visitar('token','cliente',t[0]+86400,t[0])
    push=q.registrar('token','cliente',t[0]+86400,inscricao())
    t[0]+=1700
    q.atividade_visita(visita,'token');q.atividade(push,'token',True)
    t[0]+=101
    assert q.processar_whatsapp(lambda *a:True,lambda *a:False,lambda *a:True)==0
    assert q.processar(lambda *a:None,lambda *a:False)==0
    q.concluir('cliente');t[0]+=1801
    q.atividade_visita(visita,'token');q.atividade(push,'token',True)
    assert not q.estado_visita(visita,'token') and not q.estado(push,'token')
    assert q.processar_whatsapp(lambda *a:True,lambda *a:False,lambda *a:True)==0
    assert q.processar(lambda *a:None,lambda *a:False)==0
    assert not q.visitar('token','cliente',t[0]+86400,t[0])[1]


def test_janela_fechada_nao_envia_whatsapp_mas_site_continua(fila):
    q,t=fila
    q.visitar('token','cliente',t[0]+86400,t[0])
    q.registrar('token','cliente',t[0]+86400,inscricao())
    t[0]+=1801
    assert q.processar_whatsapp(lambda *a: (_ for _ in ()).throw(AssertionError()),lambda *a:False,lambda *a:False)==0
    assert q.processar(lambda *a:None,lambda *a:False)==1


def test_reinicio_nao_duplica_ashley_e_novo_link_respeita_24h(fila):
    q,t=fila
    q.visitar('token','cliente',t[0]+86400,t[0]);t[0]+=1801
    envios=[]
    q.processar_whatsapp(lambda *a:envios.append(a) or True,lambda *a:False,lambda *a:True)
    q=FilaLembretes(q.caminho,relogio=lambda:t[0])
    q.visitar('novo-token','cliente',t[0]+86400,t[0]);t[0]+=1801
    q.processar_whatsapp(lambda *a:envios.append(a) or True,lambda *a:False,lambda *a:True)
    assert len(envios)==1


def test_timeout_ambiguo_no_whatsapp_nao_dispara_repetido(fila):
    q,t=fila;q.visitar('token','cliente',t[0]+86400,t[0]);t[0]+=1801
    envios=[]
    def enviar(*a):envios.append(a);raise TimeoutError()
    q.processar_whatsapp(enviar,lambda *a:False,lambda *a:True)
    t[0]+=601;q.processar_whatsapp(enviar,lambda *a:False,lambda *a:True)
    assert len(envios)==1


def test_pedido_no_banco_impede_ashley(fila):
    q,t=fila;q.visitar('token','cliente',t[0]+86400,t[0]);t[0]+=1801
    assert q.processar_whatsapp(lambda *a: (_ for _ in ()).throw(AssertionError()),lambda *a:True,lambda *a:True)==0


def test_api_registra_visita_sem_botao_sem_carrinho_sem_permissao(api):
    app,c,token=api
    r=c.post('/api/publico/lembrete/visita',json={'token':token,'modo':'pedido'})
    assert r.status_code==200 and r.json()['ativo']
    codigo=r.json()['id']
    assert c.post('/api/publico/lembrete/visita-estado',json={'token':token,'id':codigo}).json()['ativo']
    assert c.post('/api/publico/lembrete/visita-atividade',json={'token':token,'id':codigo}).status_code==200
    assert c.post('/api/publico/lembrete/visita',json={'token':'invalid'}).status_code==403
    assert not c.post('/api/publico/lembrete/visita',json={'token':token,'modo':'orcamento'}).json()['ativo']


def test_push_pode_inscrever_sem_itens_so_com_permissao_nativa(api):
    app,c,token=api
    r=c.post('/api/publico/lembrete/inscricao',json={'token':token,'consentimento':True,'automatico':True,'inscricao':inscricao()})
    assert r.status_code==200


def test_ashley_monta_convite_sem_enviar_em_teste(api,monkeypatch):
    app,c,token=api
    monkeypatch.setattr(app,'_janela_lembrete_whatsapp',lambda *a:True)
    monkeypatch.setattr(app,'registrar_mensagem',lambda *a:None)
    envios=[]
    async def enviar(telefone,texto):envios.append((telefone,texto));return True
    monkeypatch.setattr(app,'enviar_mensagem_meta',enviar)
    assert asyncio.run(app._enviar_lembrete_catalogo_whatsapp('cliente',token,0))
    assert token in envios[0][1] and 'PARAR' in envios[0][1]
    monkeypatch.setattr(app,'_janela_lembrete_whatsapp',lambda *a:False)
    assert not asyncio.run(app._enviar_lembrete_catalogo_whatsapp('cliente',token,0))
    assert len(envios)==1


def test_parar_cancela_antes_do_atendimento_humano(api,monkeypatch):
    app,c,token=api
    tel=app.ler_token_catalogo(token)
    import time
    codigo,_=app._fila_lembretes.visitar(token,tel,time.time()+86400,time.time())
    monkeypatch.setattr(app,'db_descadastrar_promo',lambda *a:False)
    resposta=asyncio.run(app.processar_mensagem(tel,'PARAR'))
    assert 'não receberá' in resposta
    assert not app._fila_lembretes.estado_visita(codigo,token)


def test_migracao_preserva_inscricoes_anteriores(fila):
    q,t=fila
    codigo=q.registrar('token','cliente',t[0]+86400,inscricao())
    with q.conexao() as con:con.execute('DROP TABLE visitas')
    nova=FilaLembretes(q.caminho,relogio=lambda:t[0])
    assert nova.estado(codigo,'token')
    assert nova.visitar('outro','cliente',t[0]+86400,t[0])[1]
