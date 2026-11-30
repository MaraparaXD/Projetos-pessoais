# Campanhas de desconto

Implementado em 10/11/2026 a partir da pesquisa em `PROMOCOES_DESCONTOS.md`.
O cadastro e a publicação são restritos a administradores. A publicação do código
não cria ofertas: cabe à loja escolher os descontos e publicar suas campanhas.

No painel, abra **Campanhas de desconto** no menu de vendas (em celulares, **Mais**).
Também é possível abrir `/campanhas` com a mesma sessão do painel.

1. Informe o nome, o percentual ou o valor em reais por unidade.
2. Escolha todos os produtos, categorias ou produtos selecionados. Se necessário,
   exclua produtos individualmente.
3. Defina início e fim no horário de Santarém. Catálogo e WhatsApp vêm marcados;
   balcão precisa ser marcado explicitamente.
4. Confira a prévia. Preços incompatíveis bloqueiam a publicação. A prévia mostra
   a campanha isolada; quando houver ofertas simultâneas vale o menor preço final.
5. Publique, agende por uma data futura ou salve um rascunho. A campanha também
   pode ser pausada. Cada alteração gera uma versão e um registro com responsável.

O preço-base permanece no cadastro. As ofertas não acumulam; em empate, prevalece
produto específico, categoria, campanha geral e menor ID. Valores são arredondados
por unidade em centavos. Itens gratuitos, frete e taxas não recebem o desconto.
Se o preço-base cair abaixo de um desconto fixo publicado, essa oferta é ignorada
para o produto até ser corrigida, preservando um preço positivo.

Catálogo, montador, consultas da Ashley e fechamento usam o mesmo cálculo por
canal. Se o preço subir durante a confirmação, o pedido é bloqueado e o cliente
precisa conferir o carrinho atualizado. A reserva de estoque e os preços finais
são registrados na mesma transação. Pedidos conservam preço original, final,
desconto, campanha e versão. Orçamentos conservam a validade existente de sete
dias e sua cotação registrada. Preço manual de balcão não recebe outro desconto.

O painel React recuperado não tem fonte disponível. A ferramenta
`tools/preparar_painel_campanhas.py` gera um asset com novo nome e duas alterações
verificadas na tela de balcão: consulta com `canal=balcao` e envio do preço conferido.
As telas de cadastro continuam usando o preço-base. O build anterior é preservado.

O histórico pode ser consultado no editor e na API autenticada
`GET /api/campanhas/{id}/historico`. O módulo de divulgação existente continua
separado: publicar uma campanha não dispara mensagens em massa.

Os testes PostgreSQL são executados somente em banco temporário `ashley_qa_*`,
sem dados reais e sem chamadas à Meta. A migração é aditiva e idempotente; o deploy
guarda backup dos arquivos e do banco na própria VPS. Se a verificação falhar,
restaura os arquivos anteriores, preservando pedidos recebidos durante o deploy.
