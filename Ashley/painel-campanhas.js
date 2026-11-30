(() => {
  // Extensão do menu existente; o build React permanece intacto.
  const inserir = () => {
    document.querySelectorAll('button').forEach(botao => {
      if (botao.textContent.trim() !== 'Promoções' || botao.nextElementSibling?.dataset.campanhas === 'true') return;
      const link = document.createElement('a');
      link.href = '/campanhas'; link.dataset.campanhas = 'true'; link.className = botao.className;
      link.style.textDecoration = 'none';
      link.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M20 13 13 20a2 2 0 0 1-3 0l-7-7V3h10l7 7a2 2 0 0 1 0 3Z"/><circle cx="7.5" cy="7.5" r="1"/></svg><span>Campanhas de desconto</span>';
      botao.insertAdjacentElement('afterend',link);
    });
  };
  new MutationObserver(inserir).observe(document.getElementById('raiz'),{childList:true,subtree:true});
  inserir();
})();
