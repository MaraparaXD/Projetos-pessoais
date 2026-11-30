(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const brl = n => Number(n).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const estados = { rascunho:'Rascunho', pausada:'Pausada', agendada:'Agendada', ativa:'Ativa', encerrada:'Encerrada' };
  let produtos = [], campanhas = [], atual = null, previaValida = false, ocupado = false;
  const selecionados = new Set(), excluidos = new Set();
  async function api(url, method = 'GET', body) {
    const r = await fetch(url, {method, headers:{'Content-Type':'application/json'}, body:body ? JSON.stringify(body) : undefined, cache:'no-store'});
    const d = await r.json().catch(() => ({}));
    if (r.status === 401) { location.href = '/login'; throw new Error('Entre novamente no painel.'); }
    if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Não foi possível concluir. Confira os campos e tente novamente.');
    return d;
  }
  function aviso(texto, erro = false) { $('aviso').textContent = texto; $('aviso').className = 'status' + (erro ? ' error' : ''); $('aviso').hidden = !texto; }
  function invalidar() { previaValida = false; $('publicar').disabled = true; $('previa').hidden = true; }
  function dataLocal(iso) { return new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Santarem',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(iso)).replace(' ','T'); }
  function corpo(estado) {
    return {nome:$('nome').value, tipo:$('tipo').value, valor:$('valor').value, alcance:$('alcance').value,
      produtos:$('alcance').value === 'produtos' ? [...selecionados] : [], categorias:$('alcance').value === 'categorias' ? [...selecionados] : [], exclusoes:[...excluidos],
      inicio:$('inicio').value + ':00-03:00', fim:$('fim').value + ':00-03:00', canais:[...document.querySelectorAll('[name=canal]:checked')].map(e=>e.value), estado, versao:atual?.versao};
  }
  function desenharLista() {
    $('lista').innerHTML = campanhas.length ? campanhas.map(c=>`<li><button type="button" data-id="${c.id}" aria-current="${c.id === atual?.id}"><strong>${esc(c.nome)}</strong><small>${c.tipo === 'percentual' ? esc(c.valor)+'%' : brl(c.valor)+' / un.'} · ${esc(c.alcance)}</small><br><span class="tag">${esc(estados[c.situacao])}</span></button></li>`).join('') : '<li class="empty">Nenhuma campanha cadastrada. Crie a primeira ao lado.</li>';
  }
  function desenharOpcoes() {
    const cat = $('alcance').value === 'categorias', q = $('busca').value.toLocaleLowerCase('pt-BR');
    $('selecao').hidden = $('alcance').value === 'todos';
    $('legenda-selecao').textContent = cat ? 'Selecionar categorias' : 'Selecionar produtos';
    const opcoes = cat ? [...new Set(produtos.map(p=>p.categoria).filter(Boolean))].map(c=>({id:c,nome:c})) : produtos;
    const visiveis = opcoes.filter(p=>p.nome.toLocaleLowerCase('pt-BR').includes(q));
    $('opcoes').innerHTML = visiveis.map((p,i)=>`<label><input type="checkbox" data-opcao="${i}" ${selecionados.has(p.id)?'checked':''}>${esc(p.nome)}</label>`).join('') || '<p class="empty">Nenhum resultado.</p>';
    $('opcoes').querySelectorAll('input').forEach(e=>e.addEventListener('change',()=>{ const id=visiveis[+e.dataset.opcao].id; e.checked?selecionados.add(id):selecionados.delete(id); invalidar(); }));
    desenharExclusoes();
  }
  function desenharExclusoes() {
    const q = $('busca-exclusoes').value.toLocaleLowerCase('pt-BR');
    $('exclusoes').innerHTML = produtos.filter(p=>p.nome.toLocaleLowerCase('pt-BR').includes(q)).map(p=>`<label><input type="checkbox" data-id="${p.id}" ${excluidos.has(p.id)?'checked':''}>${esc(p.nome)}</label>`).join('') || '<p class="empty">Nenhum resultado.</p>';
  }
  function tipo() { const fixo=$('tipo').value==='fixo'; $('label-valor').textContent=fixo?'Desconto por unidade (R$)':'Percentual de desconto (%)'; $('valor').max=fixo?'9999999999':'99.99'; }
  async function abrir(c = null) {
    atual=c; selecionados.clear(); excluidos.clear(); $('formulario').reset(); $('busca').value=''; $('busca-exclusoes').value='';
    if(c) {
      ['nome','tipo','valor','alcance'].forEach(k=>$(k).value=c[k]);
      $('inicio').value=dataLocal(c.inicio); $('fim').value=dataLocal(c.fim);
      (c.alcance==='categorias'?c.categorias:c.produtos).forEach(x=>selecionados.add(x)); c.exclusoes.forEach(x=>excluidos.add(x));
      document.querySelectorAll('[name=canal]').forEach(e=>e.checked=c.canais.includes(e.value));
    } else {
      $('inicio').value=dataLocal(Date.now()); $('fim').value=dataLocal(Date.now()+7*86400000);
    }
    $('titulo-editor').textContent=c?'Editar campanha':'Nova campanha';
    $('situacao').textContent=c?`${estados[c.situacao]} · versão ${c.versao}`:'Salve um rascunho ou confira a prévia antes de publicar.';
    $('publicar').textContent=c?.estado==='publicada'?'Atualizar campanha':'Publicar campanha';
    $('pausar').hidden=c?.estado!=='publicada'; $('historico-box').hidden=!c;
    $('historico').textContent=''; invalidar(); aviso(''); tipo(); desenharOpcoes(); desenharLista();
    if(c) {
      try { const h=await api(`/api/campanhas/${c.id}/historico`); if(atual?.id!==c.id)return;
        $('historico').innerHTML='<table><thead><tr><th>Versão</th><th>Responsável</th><th>Alteração</th></tr></thead><tbody>'+h.map(x=>`<tr><td>${x.versao}</td><td>${esc(x.usuario)}</td><td>${esc(x.config.nome)} · ${esc(estados[x.config.estado])}<br>${esc(new Date(x.criado_em).toLocaleString('pt-BR',{timeZone:'America/Santarem'}))}</td></tr>`).join('')+'</tbody></table>';
      }catch(e){aviso(e.message,true);}
    }
  }
  async function acao(f) { if(ocupado)return; ocupado=true; $('formulario').setAttribute('aria-busy','true'); document.querySelectorAll('.actions button').forEach(b=>b.disabled=true); try{await f();}catch(e){aviso(e.message,true);}finally{ocupado=false;$('formulario').removeAttribute('aria-busy');document.querySelectorAll('.actions button').forEach(b=>b.disabled=false);$('publicar').disabled=!previaValida;} }
  async function salvar(estado) {
    if(!$('formulario').reportValidity())return;
    if(estado==='publicada'&&!previaValida)return;
    const c=await api(atual?`/api/campanhas/${atual.id}`:'/api/campanhas',atual?'PUT':'POST',corpo(estado));
    campanhas=await api('/api/campanhas'); await abrir(c);
    aviso(estado==='publicada'?`Campanha ${estados[c.situacao].toLowerCase()}. Os preços serão aplicados automaticamente nos canais selecionados.`:estado==='pausada'?'Campanha pausada. Novas compras usarão as demais ofertas vigentes ou o preço-base.':'Rascunho salvo. Confira a prévia para publicar.');
  }
  $('formulario').addEventListener('input', invalidar);
  $('formulario').addEventListener('change', invalidar);
  $('alcance').addEventListener('change',()=>{selecionados.clear();desenharOpcoes();});
  $('tipo').addEventListener('change',tipo); $('busca').addEventListener('input',desenharOpcoes); $('busca-exclusoes').addEventListener('input',desenharExclusoes);
  $('exclusoes').addEventListener('change',e=>{const id=+e.target.dataset.id;e.target.checked?excluidos.add(id):excluidos.delete(id);invalidar();});
  $('lista').addEventListener('click',e=>{const b=e.target.closest('[data-id]');if(b&&!ocupado)abrir(campanhas.find(c=>c.id===+b.dataset.id));});
  $('nova').addEventListener('click',()=>{if(!ocupado){abrir();$('nome').focus();}});
  $('rascunho').addEventListener('click',()=>acao(()=>salvar('rascunho')));
  $('pausar').addEventListener('click',()=>acao(()=>salvar('pausada')));
  $('formulario').addEventListener('submit',e=>{e.preventDefault();acao(()=>salvar('publicada'));});
  $('ver-previa').addEventListener('click',()=>acao(async()=>{
    if(!$('formulario').reportValidity())return;
    const consulta=corpo('rascunho'), assinatura=JSON.stringify(consulta);
    const d=await api('/api/campanhas/previa','POST',consulta);
    if(assinatura!==JSON.stringify(corpo('rascunho'))){invalidar();aviso('Os campos mudaram durante a consulta. Confira uma nova prévia.');return;}
    $('resumo-previa').textContent=`${d.afetados} produto(s) pago(s) elegível(is). ${d.invalidos ? d.invalidos+' preço(s) incompatível(is): ajuste o desconto ou exclua esses produtos.' : 'Confira os valores abaixo antes de publicar.'}`;
    $('linhas-previa').innerHTML=d.itens.map(p=>`<tr class="${p.invalido?'bad':''}"><td>${esc(p.nome)}${p.invalido?' — ajuste necessário':p.gratuito?' — gratuito':''}</td><td class="money">${brl(p.preco_original)}</td><td class="money">${brl(p.preco)}</td></tr>`).join('');
    $('previa').hidden=false;previaValida=d.afetados>0&&d.invalidos===0; aviso(d.invalidos?'A publicação está bloqueada até corrigir os preços indicados.':'Prévia atualizada.',!!d.invalidos);
  }));
  Promise.all([api('/api/campanhas'),api('/api/campanhas/produtos')]).then(([c,p])=>{campanhas=c;produtos=p;abrir();}).catch(e=>{aviso(e.message,true);$('lista').innerHTML='<li class="empty">Não foi possível carregar. Reabra a página após conferir seu acesso.</li>';document.querySelectorAll('form input,form select,form button,#nova').forEach(e=>e.disabled=true);});
})();
