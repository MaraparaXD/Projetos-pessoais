# Ashley — base genérica

Aplicação independente preparada para configurar uma nova empresa. O projeto não
inclui dados operacionais, contas, credenciais, contatos, logotipos ou imagens de
clientes. Banco, produtos, fretes, pedidos, conversas, usuários cadastrados e
inscrições de notificações devem começar vazios.

## Conteúdo

- Backend FastAPI/PostgreSQL, integrações WhatsApp e IA opcional.
- Painel web compilado, com identidade neutra e contatos de exemplo.
- Catálogo, montagem de buquê, pedidos, orçamentos e página de foto do pedido.
- Campanhas de desconto por todos os produtos, categorias ou itens selecionados.
- Mensagem do cartão com limite de 10.000 caracteres e contador.
- Lembretes automáticos pela Ashley no WhatsApp e pelo site, a partir da visita ao catálogo pessoal.
- Arquivo de configuração de exemplo, criação de novos segredos, auxiliares de webhook/2FA e testes isolados.
- Cadastro e edição de produtos com foto de capa, prévia, troca e remoção.

O fonte React/TypeScript do painel não estava disponível no conjunto recuperado; este pacote inclui o painel compilado funcional. Mudanças estruturais nesse painel exigem recuperar seu projeto fonte. O backend e as páginas HTML/JavaScript estão incluídos em formato editável.

Os fluxos de catálogo e buquê foram preservados. Para outros segmentos, adapte também os textos e os fluxos comerciais; limpar a identidade não transforma automaticamente a aplicação em um sistema de qualquer setor.

## Preparar a configuração

Requisitos: Python 3.12 ou superior e PostgreSQL. Use um banco novo e credenciais próprias para esta instalação.

```powershell
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe configurar.py
```

Em Linux, use `.venv/bin/python` no lugar de `./.venv/Scripts/python.exe`.

Edite o novo `.env` antes de iniciar:

1. Nome, descrição, fuso e horário da nova empresa.
2. `DATABASE_URL` de um PostgreSQL vazio, por exemplo com a estrutura `postgresql://USUARIO:SENHA@HOST:5432/BANCO`.
3. `WA_TOKEN`, `WA_PHONE_ID`, `WA_NUMERO_LOJA` e `WA_APP_SECRET` da nova conta WhatsApp Business.
4. Seu domínio em `URL_PUBLICA` e o contato responsável por notificações em `WEBPUSH_CONTATO`.
5. Horários, pagamento e taxas comerciais. Nenhuma taxa de fora de horário está habilitada por padrão.

`configurar.py` gera valores novos para `SESSION_SECRET`, `VERIFY_TOKEN` e `PAINEL_PASS` somente quando você o executa. Esses valores não estão no ZIP. O script recusa sobrescrever um `.env` existente e não imprime segredos no terminal.

O nome mostrado no catálogo vem da configuração da empresa. O painel compilado usa textos neutros em alguns pontos; os contatos `example.com` são marcadores que precisam ser substituídos antes da publicação. Os ícones incluídos são novos e neutros.

## Executar

```powershell
./.venv/Scripts/python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

O schema PostgreSQL é criado na primeira inicialização. Não restaure dumps de outra empresa. Cadastre os produtos, fretes, condições e contas da nova empresa no painel. Conversas, mídias e filas de notificações passam a ser gravadas em `dados/` durante o uso; essa pasta está vazia no pacote.

O painel fica em `http://127.0.0.1:8000/painel`. Os links pessoais do catálogo são gerados pela Ashley ou pelo painel; eles não existem antes de configurar a nova instalação.

Para produção, use HTTPS, a configuração de proxy de exemplo em `deploy/` e um serviço dedicado. O exemplo de domínio é reservado para documentação e não aponta a nenhum servidor real. O gerador de webhook só deve ser executado após preencher a nova conta Meta e tornar o domínio público acessível.

## Notificações e cartão

O limite do cartão é de 10.000 unidades UTF-16, igual ao `maxlength` do navegador; alguns emojis contam como duas. Texto acima desse limite é recusado sem truncamento silencioso.

A visita ao catálogo pessoal inicia automaticamente uma contagem de 30 minutos sem atividade, mesmo com o carrinho vazio. A Ashley envia o convite de retorno pelo WhatsApp dentro da janela de atendimento da Meta, e o site apresenta um aviso. Não há botão de ativação do lembrete por pedido.

Para a notificação do site na barra do celular, permanece a permissão nativa do navegador. O diálogo é solicitado durante uma interação normal com o pedido; se a permissão já foi concedida, a inscrição é automática. Recusar essa permissão não cancela o lembrete da Ashley nem o aviso dentro do site. No iPhone/iPad, Web Push exige adicionar o catálogo à Tela de Início.

Pedido ou orçamento concluído cancela os canais. PARAR também cancela os lembretes pendentes. Há no máximo uma tentativa de WhatsApp por telefone em 24 horas; timeout ambíguo não provoca novo disparo. Fora da janela de atendimento não é enviada mensagem livre. Templates de reengajamento não estão configurados nesta base.

A fila e a chave VAPID são criadas na pasta de dados da nova empresa. Nenhuma visita, telefone, inscrição ou chave da implantação anterior está incluída. O recebimento real em aparelho físico precisa ser validado no novo ambiente.

## Fotos de produtos

No painel, abra **Produtos → Novo produto** e escolha uma foto JPG, PNG ou WebP
de até 5 MB. A prévia aparece antes do cadastro. Na edição, é possível trocar a
foto, remover a atual ou preservar a imagem enquanto outros campos são alterados.

O servidor verifica o conteúdo real da imagem, recusa formatos disfarçados,
corrige a orientação, limita o maior lado a 1.600 px e grava um JPEG sem EXIF ou
outros metadados. O nome original do arquivo não é usado no caminho público.
O cadastro continua funcionando sem foto e permanece restrito a administradores.

O bundle do painel pode ser reconstruído com:

```powershell
python tools/build_produto_foto.py
```

O comando requer Node.js/npm apenas para recompilar o painel. O bundle compilado
já está incluído, então isso não é necessário para executar a aplicação.

## Testes

```powershell
./.venv/Scripts/python.exe -m pip install pytest
./.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q tests
```

Os testes usam diretórios temporários e dependências simuladas, não acessam o banco real e não enviam WhatsApp. Os dados fictícios presentes nos testes não são importados para a aplicação.

## Verificação do pacote

O repositório não contém `.env` real, segredos gerados, chave VAPID, banco
SQLite, dump PostgreSQL, conversas, logs, backups, ambiente virtual ou imagens
de produtos de clientes.
