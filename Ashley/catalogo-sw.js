/* Este worker recebe lembretes; não intercepta nem armazena páginas ou pedidos. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

self.addEventListener('push', event => {
    event.waitUntil((async () => {
        let dados;
        try { dados = event.data.json(); } catch (_) { return; }
        if (!dados.id || !dados.token) return;
        const url = new URL(dados.url, self.location.origin);
        if (url.origin !== self.location.origin || url.pathname !== `/catalogo/${dados.token}`) return;
        // Um push que estava em trânsito não aparece depois de concluir ou cancelar.
        try {
            const r = await fetch('/api/publico/lembrete/estado', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
                body: JSON.stringify({ token: dados.token, id: dados.id }),
            });
            if (!r.ok || !(await r.json()).ativo) return;
        } catch (_) { return; }
        await self.registration.showNotification(dados.titulo, {
            body: dados.texto, icon: '/painel-app/logo-empresa-192.png',
            tag: `catalogo-${dados.id}`, data: { url: url.href, token: dados.token },
        });
    })());
});

self.addEventListener('notificationclick', event => {
    event.notification.close();
    event.waitUntil((async () => {
        const url = new URL(event.notification.data.url);
        if (url.origin !== self.location.origin || !url.pathname.startsWith('/catalogo/')) return;
        const janelas = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
        for (const janela of janelas) {
            if (new URL(janela.url).pathname.startsWith('/catalogo/')) {
                await janela.navigate(url.href); return janela.focus();
            }
        }
        return self.clients.openWindow(url.href);
    })());
});

self.addEventListener('message', event => {
    if (event.data?.tipo !== 'concluir-catalogo') return;
    event.waitUntil((async () => {
        for (const aviso of await self.registration.getNotifications()) {
            if (aviso.data?.token === event.data.token) aviso.close();
        }
    })());
});
