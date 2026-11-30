/* Lembretes automáticos da Ashley e do site; apenas Web Push exige permissão nativa. */
class CatalogoLembretes {
    constructor({token, modo}) {
        Object.assign(this, {token, modo, cart: [], id: '', visitaId: '', visitaAtiva: false,
            finalizado: false, config: null, ultimaInteracao: Date.now(), ultimoEnvio: 0,
            fila: Promise.resolve(), siteAvisado: false});
        this.chave = `ashley:catalogo:v1:${token}`;
        const m = document.getElementById('catalogo-manifesto');
        if (m) m.href = `/api/publico/catalogo-manifesto?token=${encodeURIComponent(token)}`;
        this.preparar();
    }
    restaurarCarrinho() {
        try {
            const s = JSON.parse(localStorage.getItem(this.chave) || 'null');
            if (s?.v !== 1 || s.expira <= Date.now() || !Array.isArray(s.cart)) return [];
            this.id = typeof s.id === 'string' ? s.id : '';
            this.siteAvisado = s.siteAvisado === true;
            this.cart = s.cart.slice(0,100).filter(c => Number.isSafeInteger(c.id) && c.id>0
                && Number.isSafeInteger(c.qty) && c.qty>0 && c.qty<=9999)
                .map(c => ({id:c.id, qty:c.qty, incluso:c.incluso===true}));
            this.assinatura = JSON.stringify(this.cart);
            return this.cart.map(c => ({...c}));
        } catch (_) { return []; }
    }
    salvar() {
        if (this.finalizado) return;
        try {
            const t = this.token.replace(/-/g,'+').replace(/_/g,'/');
            const expira = Number(atob(t+'='.repeat((4-t.length%4)%4)).split('|')[1])*1000;
            localStorage.setItem(this.chave, JSON.stringify({v:1, expira, cart:this.cart,
                id:this.id, siteAvisado:this.siteAvisado}));
        } catch (_) {}
    }
    requisitar(rota, dados={}) {
        const tarefa = this.fila.catch(()=>{}).then(async ()=>{
            const r = await fetch(`/api/publico/lembrete/${rota}`, {method:'POST',
                headers:{'Content-Type':'application/json'}, keepalive:true,
                body:JSON.stringify({token:this.token,...dados})});
            const c = await r.json().catch(()=>({}));
            if (!r.ok) throw new Error(c.detail || 'Lembrete indisponível.');
            return c;
        });
        this.fila = tarefa;
        return tarefa;
    }
    async preparar() {
        if (this.modo !== 'pedido') return;
        try {
            const v = await this.requisitar('visita',{modo:this.modo});
            if (this.finalizado || !v.ativo) return;
            this.visitaId=v.id; this.visitaAtiva=true; this.minutos=v.minutos; this.ultimoEnvio=Date.now();
            this.agendarAviso();
            for (const n of ['pointerdown','keydown','input','scroll'])
                document.addEventListener(n,()=>this.interagir(false),{passive:true});
            this.intervalo=setInterval(()=>{
                if (!document.hidden && this.ultimaInteracao>this.ultimoEnvio) this.sincronizar();
            },60000);
            window.addEventListener('pagehide',()=>{
                if (this.finalizado || !this.visitaAtiva) return;
                const send=(rota,dados)=>navigator.sendBeacon(`/api/publico/lembrete/${rota}`,
                    new Blob([JSON.stringify({token:this.token,...dados})],{type:'application/json'}));
                send('visita-atividade',{id:this.visitaId});
                if (this.id) send('atividade',{id:this.id,tem_itens:true});
            });
            document.addEventListener('visibilitychange',()=>{
                if (!document.hidden) {this.interagir(false);this.sincronizar();}
            });
            const r=await fetch(`/api/publico/lembrete/config?token=${encodeURIComponent(this.token)}`,{cache:'no-store'});
            if (!r.ok || this.finalizado) return;
            this.config=await r.json();
            this.suportado=window.isSecureContext && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
            if (!this.suportado || !this.config.disponivel) return;
            this.registro=await navigator.serviceWorker.register('/catalogo-sw.js',{scope:'/catalogo/'});
            await navigator.serviceWorker.ready;
            if (Notification.permission==='granted') this.inscreverPush();
        } catch (_) {}
    }
    interagir(pedirPermissao=true) {
        if (this.finalizado || this.modo!=='pedido') return;
        this.ultimaInteracao=Date.now();this.agendarAviso();
        if (!pedirPermissao || !this.suportado || !this.registro || !this.config?.disponivel) return;
        if (Notification.permission==='granted') {this.inscreverPush();return;}
        if (Notification.permission==='denied' || this.permissaoPedida) return;
        try {if (sessionStorage.getItem('ashley:permissao-notificacao')) return;} catch (_) {}
        this.permissaoPedida=true;
        try {sessionStorage.setItem('ashley:permissao-notificacao','1');} catch (_) {}
        // O clique de adicionar/abrir o pedido aciona só o diálogo nativo do navegador.
        Notification.requestPermission().then(p=>{if(p==='granted')this.inscreverPush();}).catch(()=>{});
    }
    async inscreverPush() {
        if (this.inscrevendo || this.inscrito || this.finalizado || !this.visitaAtiva) return;
        this.inscrevendo=true;
        try {
            const k=this.config.chave_publica.replace(/-/g,'+').replace(/_/g,'/');
            const applicationServerKey=Uint8Array.from(atob(k+'='.repeat((4-k.length%4)%4)),c=>c.charCodeAt(0));
            const sub=await this.registro.pushManager.getSubscription()
                || await this.registro.pushManager.subscribe({userVisibleOnly:true,applicationServerKey});
            if (this.finalizado) return;
            const r=await this.requisitar('inscricao',{consentimento:Notification.permission==='granted',
                automatico:true,inscricao:sub.toJSON()});
            this.id=r.id;
            if (this.finalizado) {await this.requisitar('cancelar',{id:this.id});return;}
            this.inscrito=true;this.salvar();
        } catch (_) {} finally {this.inscrevendo=false;}
    }
    atualizar(cart) {
        if(this.finalizado)return;
        const s=JSON.stringify(cart);
        if(s===this.assinatura)return;
        this.cart=cart.map(c=>({id:c.id,qty:c.qty,incluso:!!c.incluso}));
        this.assinatura=s;this.salvar();
    }
    sincronizar() {
        if(this.finalizado || !this.visitaAtiva)return;
        this.ultimoEnvio=Date.now();
        this.requisitar('visita-atividade',{id:this.visitaId}).catch(()=>{});
        if(this.id)this.requisitar('atividade',{id:this.id,tem_itens:true}).catch(()=>{});
    }
    agendarAviso() {
        clearTimeout(this.timerAviso);
        if(!this.visitaAtiva || this.siteAvisado || this.finalizado)return;
        this.timerAviso=setTimeout(()=>this.avisarNoSite(),this.minutos*60000);
    }
    async avisarNoSite() {
        if(document.hidden || this.finalizado || this.siteAvisado || !this.visitaAtiva)return;
        try {
            const r=await this.requisitar('visita-estado',{id:this.visitaId});
            if(!r.ativo || this.finalizado)return;
            this.siteAvisado=true;this.salvar();
            const texto='Ainda não finalizou seu pedido? Continue pelo catálogo ou fale com a Ashley no WhatsApp.';
            const status=document.getElementById('lembrete-status');
            if(status){status.textContent=texto;status.classList.remove('hidden');}
            document.dispatchEvent(new CustomEvent('ashley:lembrete',{detail:texto}));
        } catch (_) {}
    }
    concluir() {
        this.finalizado=true;this.visitaAtiva=false;this.cart=[];
        clearTimeout(this.timerAviso);clearInterval(this.intervalo);
        try{localStorage.removeItem(this.chave);}catch(_){}
        this.registro?.active?.postMessage({tipo:'concluir-catalogo',token:this.token});
        document.getElementById('lembrete-status')?.classList.add('hidden');
    }
}
