"""Campanhas automáticas por unidade; cálculo único, sem alterar preço-base."""
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENTAVO = Decimal('0.01')


def dinheiro(valor):
    try:
        numero = Decimal(str(valor))
        if not numero.is_finite() or abs(numero) > Decimal('9999999999'):
            raise ValueError('Valor monetário inválido.')
        return numero.quantize(CENTAVO, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError):
        raise ValueError('Valor monetário inválido.') from None


def instante(valor):
    if isinstance(valor, str):
        try:
            valor = datetime.fromisoformat(valor.replace('Z', '+00:00'))
        except ValueError:
            raise ValueError('Data inválida.') from None
    if not isinstance(valor, datetime) or valor.tzinfo is None:
        raise ValueError('Informe data e hora com o fuso da loja.')
    return valor.astimezone(timezone.utc)


def validar(dados):
    if not isinstance(dados, dict):
        raise ValueError('Campanha inválida.')
    nome = str(dados.get('nome') or '').strip()
    tipo, alcance = dados.get('tipo'), dados.get('alcance')
    valor = dinheiro(dados.get('valor', 0))
    if not nome or len(nome) > 120:
        raise ValueError('Informe um nome de até 120 caracteres.')
    if tipo not in ('percentual', 'fixo') or valor <= 0 or (tipo == 'percentual' and valor >= 100):
        raise ValueError('Use percentual entre 0 e 100 ou valor fixo positivo por unidade.')
    if alcance not in ('todos', 'categorias', 'produtos'):
        raise ValueError('Selecione todos, categorias ou produtos.')
    def ids(chave):
        lista = dados.get(chave, [])
        if not isinstance(lista, list) or len(lista) > 10000:
            raise ValueError('Seleção de produtos inválida.')
        if any(type(x) is not int or x < 1 for x in lista):
            raise ValueError('Seleção de produtos inválida.')
        return sorted(set(lista))
    categorias = dados.get('categorias', [])
    if not isinstance(categorias, list) or any(not isinstance(c, str) or not c.strip() or len(c) > 60 for c in categorias):
        raise ValueError('Seleção de categorias inválida.')
    categorias = sorted(set(c.strip() for c in categorias))
    produtos, exclusoes = ids('produtos'), ids('exclusoes')
    canais = dados.get('canais', ['catalogo', 'whatsapp'])
    if not isinstance(canais, list) or not canais or any(c not in ('catalogo', 'whatsapp', 'balcao') for c in canais):
        raise ValueError('Selecione os canais da campanha.')
    if alcance == 'categorias' and not categorias or alcance == 'produtos' and not produtos:
        raise ValueError('Selecione ao menos uma categoria ou produto.')
    inicio, fim = instante(dados.get('inicio')), instante(dados.get('fim'))
    if fim <= inicio:
        raise ValueError('O fim deve ser posterior ao início.')
    estado = dados.get('estado', 'rascunho')
    if estado not in ('rascunho', 'publicada', 'pausada'):
        raise ValueError('Situação inválida.')
    return dict(nome=nome, tipo=tipo, valor=str(valor), alcance=alcance,
                produtos=produtos if alcance == 'produtos' else [],
                categorias=categorias if alcance == 'categorias' else [], exclusoes=exclusoes,
                canais=sorted(set(canais)), inicio=inicio.isoformat(), fim=fim.isoformat(), estado=estado)


def situacao(campanha, agora=None):
    agora = agora or datetime.now(timezone.utc)
    if campanha['estado'] != 'publicada':
        return campanha['estado']
    if agora < instante(campanha['inicio']):
        return 'agendada'
    return 'ativa' if agora < instante(campanha['fim']) else 'encerrada'


def elegivel(produto, campanha):
    return (produto['id'] not in campanha['exclusoes'] and (
        campanha['alcance'] == 'todos' or
        campanha['alcance'] == 'produtos' and produto['id'] in campanha['produtos'] or
        campanha['alcance'] == 'categorias' and (produto.get('categoria') or '') in campanha['categorias']))


def preco_campanha(base, campanha):
    valor = dinheiro(campanha['valor'])
    return dinheiro(base * (1 - valor / 100) if campanha['tipo'] == 'percentual' else base - valor)


def precificar(produto, campanhas, canal='catalogo', agora=None, incluso=False):
    base = dinheiro(produto['preco']) if not incluso else Decimal('0.00')
    final, escolhida = base, None
    agora = agora or datetime.now(timezone.utc)
    candidatas = sorted(campanhas, key=lambda c: ({'produtos': 0, 'categorias': 1, 'todos': 2}[c['alcance']], c.get('id', 0)))
    if base > 0:
        for c in candidatas:
            if canal not in c['canais'] or situacao(c, agora) != 'ativa' or not elegivel(produto, c):
                continue
            novo = preco_campanha(base, c)
            if Decimal('0.00') < novo < final:
                final, escolhida = novo, c
    return {'preco': float(final), 'preco_original': float(base),
            'desconto_unitario': float(base - final),
            'campanha_desconto': ({k: escolhida[k] for k in ('id', 'versao', 'nome')} if escolhida else None)}


class PrecoAlterado(ValueError):
    pass


def conferir_preco(preco, esperado):
    if esperado is not None and dinheiro(preco) > dinheiro(esperado):
        raise PrecoAlterado('O preço mudou. Confira o carrinho atualizado e confirme novamente.')


def migrar(cur):
    cur.execute('''CREATE TABLE IF NOT EXISTS campanhas_desconto (
        id SERIAL PRIMARY KEY, config JSONB NOT NULL, versao INTEGER NOT NULL DEFAULT 1,
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(), atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW())''')
    cur.execute('''CREATE TABLE IF NOT EXISTS campanhas_desconto_auditoria (
        id BIGSERIAL PRIMARY KEY, campanha_id INTEGER NOT NULL REFERENCES campanhas_desconto(id),
        versao INTEGER NOT NULL, usuario VARCHAR(120) NOT NULL, config JSONB NOT NULL,
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW())''')
    cur.execute('ALTER TABLE vendas_balcao ADD COLUMN IF NOT EXISTS desconto_snapshot JSONB')


def carregar(cur):
    cur.execute("SELECT id, config, versao FROM campanhas_desconto WHERE config->>'estado' = 'publicada' ORDER BY id")
    return [dict(r['config'], id=r['id'], versao=r['versao']) for r in cur.fetchall()]


def aplicar(cur, produtos, canal='catalogo'):
    campanhas = carregar(cur)
    agora = datetime.now(timezone.utc)
    return [dict(p, **precificar(p, campanhas, canal, agora)) for p in produtos]


class Campanhas:
    def __init__(self, cursor):
        self.cursor = cursor

    def listar(self):
        with self.cursor() as cur:
            cur.execute('SELECT id, config, versao FROM campanhas_desconto ORDER BY id DESC')
            return [dict(r['config'], id=r['id'], versao=r['versao'], situacao=situacao(r['config'])) for r in cur.fetchall()]

    def produtos(self):
        with self.cursor() as cur:
            cur.execute('SELECT id, nome, categoria, preco FROM produtos WHERE ativo = TRUE ORDER BY nome')
            return [dict(p, preco=float(p['preco'])) for p in cur.fetchall()]

    @staticmethod
    def _previa(cur, config):
        cur.execute('SELECT id, nome, categoria, preco FROM produtos WHERE ativo = TRUE ORDER BY nome')
        produtos = cur.fetchall()
        ids = {p['id'] for p in produtos}
        cats = {p.get('categoria') for p in produtos}
        if set(config['produtos'] + config['exclusoes']) - ids or set(config['categorias']) - cats:
            raise ValueError('Há produtos ou categorias removidos/inativos na seleção. Atualize a seleção.')
        linhas = []
        for p in produtos:
            if not elegivel(p, config):
                continue
            base = dinheiro(p['preco'])
            final = preco_campanha(base, config)
            # Produtos gratuitos não recebem desconto; valor fixo incompatível bloqueia publicação.
            invalido = base > 0 and (final <= 0 or final >= base)
            linhas.append(dict(id=p['id'], nome=p['nome'], preco_original=float(base),
                               preco=float(final) if base > 0 else 0, invalido=invalido, gratuito=base == 0))
        return dict(itens=linhas, afetados=sum(not p['gratuito'] for p in linhas),
                    invalidos=sum(p['invalido'] for p in linhas))

    def previa(self, dados):
        config = validar(dados)
        with self.cursor() as cur:
            return self._previa(cur, config)

    def salvar(self, dados, usuario, campanha_id=None):
        config = validar(dados)
        with self.cursor() as cur:
            if campanha_id is not None:
                cur.execute('SELECT versao FROM campanhas_desconto WHERE id = %s FOR UPDATE', (campanha_id,))
                atual = cur.fetchone()
                if not atual:
                    raise LookupError('Campanha não encontrada.')
                if dados.get('versao') != atual['versao']:
                    raise PrecoAlterado('A campanha foi alterada por outro administrador. Reabra antes de salvar.')
            if config['estado'] == 'publicada':
                previa = self._previa(cur, config)
                if previa['invalidos'] or not previa['afetados']:
                    raise ValueError('Confira a prévia: há preços incompatíveis ou nenhum produto pago elegível.')
            if campanha_id is None:
                cur.execute('INSERT INTO campanhas_desconto(config) VALUES (%s) RETURNING id, versao', (json.dumps(config),))
            else:
                cur.execute('UPDATE campanhas_desconto SET config=%s, versao=versao+1, atualizado_em=NOW() WHERE id=%s RETURNING id, versao', (json.dumps(config), campanha_id))
            linha = cur.fetchone()
            cur.execute('INSERT INTO campanhas_desconto_auditoria(campanha_id,versao,usuario,config) VALUES (%s,%s,%s,%s)',
                        (linha['id'], linha['versao'], usuario, json.dumps(config)))
            return dict(config, **linha, situacao=situacao(config))

    def historico(self, campanha_id):
        with self.cursor() as cur:
            cur.execute('SELECT versao, usuario, config, criado_em FROM campanhas_desconto_auditoria WHERE campanha_id=%s ORDER BY versao DESC', (campanha_id,))
            return [dict(r, criado_em=r['criado_em'].isoformat()) for r in cur.fetchall()]
